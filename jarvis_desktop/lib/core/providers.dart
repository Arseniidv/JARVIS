import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import 'auth/auth_service.dart';
import 'config/app_config.dart';
import 'models/conversation.dart';
import 'models/jarvis_event.dart';
import 'models/message.dart';
import 'network/api_client.dart';
import 'storage/secure_storage.dart';
import 'websocket/ws_client.dart';

// ---------------------------------------------------------------------------
// Infrastructure
// ---------------------------------------------------------------------------

final sharedPreferencesProvider = Provider<SharedPreferences>((ref) {
  throw UnimplementedError('Override in ProviderScope');
});

final secureStorageProvider = Provider<SecureStorage>((ref) {
  return SecureStorage(ref.watch(sharedPreferencesProvider));
});

class ServerUrlController extends StateNotifier<String> {
  static const _key = 'jarvis_server_url';
  final SharedPreferences _prefs;

  ServerUrlController(this._prefs) : super(AppConfig.apiBaseUrl) {
    final saved = _prefs.getString(_key);
    if (saved != null && saved.trim().isNotEmpty) {
      state = saved.trim();
    }
  }

  Future<void> set(String url) async {
    final normalized = url.trim().replaceAll(RegExp(r'/+$'), '');
    if (normalized.isEmpty) return;
    state = normalized;
    await _prefs.setString(_key, normalized);
  }
}

final serverUrlProvider =
    StateNotifierProvider<ServerUrlController, String>((ref) {
  return ServerUrlController(ref.watch(sharedPreferencesProvider));
});

final authServiceProvider = Provider<AuthService>((ref) {
  return AuthService(ref.watch(secureStorageProvider));
});

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient(
    httpClient: ref.watch(httpClientProvider),
    authService: ref.watch(authServiceProvider),
    baseUrl: ref.watch(serverUrlProvider),
  );
});

final httpClientProvider = Provider<http.Client>((ref) {
  return http.Client();
});

// ---------------------------------------------------------------------------
// Auth state
// ---------------------------------------------------------------------------

enum AuthStatus { unknown, authenticated, unauthenticated }

class AuthState {
  final AuthStatus status;
  final String? userId;
  final String? displayName;

  const AuthState({
    this.status = AuthStatus.unknown,
    this.userId,
    this.displayName,
  });

  bool get isAuthenticated => status == AuthStatus.authenticated;
}

class AuthController extends StateNotifier<AuthState> {
  final AuthService _auth;
  final ApiClient _api;

  AuthController(this._auth, this._api) : super(const AuthState());

  Future<void> initialize() async {
    try {
      await _auth.initialize();
    } catch (_) {
      // Corrupt/unavailable secure storage must not brick the app.
    }
    state = _auth.isAuthenticated
        ? AuthState(
            status: AuthStatus.authenticated,
            userId: _auth.userId,
          )
        : const AuthState(status: AuthStatus.unauthenticated);
  }

  /// Start device pairing: backend messages the owner in Telegram with
  /// confirm/deny buttons. Returns the pairing id to poll.
  Future<String> startTelegramPairing() async {
    final response = await _api.post('/api/auth/pair/start');
    return response['pairing_id'] as String? ?? '';
  }

  /// Poll pairing status: pending | confirmed | denied | expired | unknown.
  Future<String> devicePairingStatus(String pairingId) async {
    final response = await _api.get(
      '/api/auth/pair/status',
      query: {'pairing_id': pairingId},
    );
    return response['status'] as String? ?? 'unknown';
  }

  /// Complete pairing after Telegram confirmation — issues a session.
  Future<void> completeTelegramPairing(String pairingId) async {
    final response = await _api.post(
      '/api/auth/pair/complete',
      body: {'pairing_id': pairingId},
    );
    final user = response['user'] as Map<String, dynamic>? ?? {};
    await _auth.setSession(
      token: response['session'] as String,
      userId: user['id'] as String? ?? '',
    );
    state = AuthState(
      status: AuthStatus.authenticated,
      userId: _auth.userId,
      displayName: user['first_name'] as String?,
    );
  }

  Future<void> logout() async {
    try {
      await _api.post('/api/auth/logout');
    } catch (_) {
      // Best effort — local session is cleared regardless.
    }
    await _auth.logout();
    state = const AuthState(status: AuthStatus.unauthenticated);
  }
}

final authControllerProvider =
    StateNotifierProvider<AuthController, AuthState>((ref) {
  final controller = AuthController(
    ref.watch(authServiceProvider),
    ref.watch(apiClientProvider),
  );
  controller.initialize();
  return controller;
});

// ---------------------------------------------------------------------------
// Realtime events
// ---------------------------------------------------------------------------

enum RealtimeStatus { disconnected, connecting, connected }

class RealtimeController extends StateNotifier<RealtimeStatus> {
  final AuthService _auth;
  final String _baseUrl;
  final _events = StreamController<JarvisEvent>.broadcast();

  WsClient? _client;
  Timer? _reconnectTimer;
  Timer? _pingTimer;
  int _attempts = 0;
  bool _stopped = true;

  RealtimeController(this._auth, this._baseUrl)
      : super(RealtimeStatus.disconnected);

  Stream<JarvisEvent> get events => _events.stream;

  void start() {
    _stopped = false;
    _connect();
  }

  void stop() {
    _stopped = true;
    _reconnectTimer?.cancel();
    _pingTimer?.cancel();
    _client?.disconnect();
    _client = null;
    state = RealtimeStatus.disconnected;
  }

  Future<void> _connect() async {
    if (_stopped || state == RealtimeStatus.connecting) return;
    state = RealtimeStatus.connecting;
    try {
      final client = WsClient(
        baseUrl: _baseUrl,
        authService: _auth,
        onMessage: (data) {
          try {
            _events.add(JarvisEvent.fromJson(data));
          } catch (_) {}
        },
        onDisconnected: _scheduleReconnect,
      );
      await client.connect();
      _client = client;
      _attempts = 0;
      state = RealtimeStatus.connected;
      _pingTimer?.cancel();
      _pingTimer = Timer.periodic(
        const Duration(seconds: 30),
        (_) => client.send({'type': 'ping'}),
      );
    } catch (_) {
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    if (_stopped) return;
    _client = null;
    if (state == RealtimeStatus.connected) {
      state = RealtimeStatus.disconnected;
    }
    _reconnectTimer?.cancel();
    final delay = Duration(
      seconds: (1 << _attempts.clamp(0, 5)).clamp(1, 30),
    );
    _attempts += 1;
    _reconnectTimer = Timer(delay, _connect);
  }

  @override
  void dispose() {
    stop();
    _events.close();
    super.dispose();
  }
}

final realtimeProvider =
    StateNotifierProvider<RealtimeController, RealtimeStatus>((ref) {
  final auth = ref.watch(authControllerProvider);
  final controller = RealtimeController(
    ref.watch(authServiceProvider),
    ref.watch(serverUrlProvider),
  );
  if (auth.isAuthenticated) {
    controller.start();
  } else {
    controller.stop();
  }
  ref.onDispose(controller.dispose);
  return controller;
});

// ---------------------------------------------------------------------------
// Domain data
// ---------------------------------------------------------------------------

final conversationsProvider = FutureProvider<List<Conversation>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response = await ref
      .watch(apiClientProvider)
      .get('/api/conversations');
  final items = response['items'] as List<dynamic>? ?? const [];
  return items
      .map((item) => Conversation.fromJson(item as Map<String, dynamic>))
      .toList();
});

final messagesProvider =
    FutureProvider.family<List<Message>, String>((ref, conversationId) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated || conversationId.isEmpty) {
    return const [];
  }
  final response = await ref.watch(apiClientProvider).get(
    '/api/conversations/$conversationId/messages',
  );
  final items = response['items'] as List<dynamic>? ?? const [];
  return items
      .map(
        (item) => Message.fromApi(
          item as Map<String, dynamic>,
          conversationId,
        ),
      )
      .toList();
});

/// Invalidate all conversation/message caches (e.g. after a WS event).
void invalidateAllChatData(WidgetRef ref) {
  ref.invalidate(conversationsProvider);
  // Invalidating the family provider disposes every family instance.
  ref.invalidate(messagesProvider);
}

// ---------------------------------------------------------------------------
// Domain data — all backed by existing backend endpoints. No mock data.
// ---------------------------------------------------------------------------

final dashboardProvider = FutureProvider<Map<String, dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const {};
  return ref.watch(apiClientProvider).get('/api/dashboard');
});

final tasksProvider = FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/tasks');
  return response['items'] as List<dynamic>? ?? const [];
});

final approvalsProvider = FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/approvals');
  return response['items'] as List<dynamic>? ?? const [];
});

final integrationsProvider = FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/integrations');
  return response['items'] as List<dynamic>? ?? const [];
});

final memoryProvider = FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/memory');
  return response['items'] as List<dynamic>? ?? const [];
});

final governanceStateProvider =
    FutureProvider<Map<String, dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const {};
  return ref.watch(apiClientProvider).get('/api/governance/state');
});

/// Pending governance approvals (exact-argument, single-use).
final governanceApprovalsProvider =
    FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/governance/approvals');
  return response['items'] as List<dynamic>? ?? const [];
});

/// Execution lifecycle records — every governed tool call.
final executionsProvider = FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/executions');
  return response['items'] as List<dynamic>? ?? const [];
});

/// Request cancellation. Returns the backend verdict — the UI must not
/// pretend an uncancellable operation was cancelled.
Future<Map<String, dynamic>> cancelExecution(
  WidgetRef ref,
  String executionId,
) async {
  final response = await ref.read(apiClientProvider).post(
        '/api/executions/$executionId/cancel',
      );
  ref.invalidate(executionsProvider);
  return response;
}

/// Approve or deny a pending governance approval, then refresh caches.
/// Returns the API response; approve may include an `execution` result
/// when the backend continued the stored action automatically.
Future<Map<String, dynamic>> decideGovernanceApproval(
  WidgetRef ref,
  String approvalId, {
  required bool approve,
}) async {
  final response = await ref.read(apiClientProvider).post(
        approve
            ? '/api/governance/approvals/approve'
            : '/api/governance/approvals/deny',
        body: {'approval_id': approvalId},
      );
  ref.invalidate(governanceApprovalsProvider);
  // An approved action may have been executed and recorded into a
  // conversation — refresh chat data so the result appears.
  invalidateAllChatData(ref);
  return response;
}

// ---------------------------------------------------------------------------
// Projects / Devices / Automations
// ---------------------------------------------------------------------------

final projectsProvider = FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/projects');
  return response['items'] as List<dynamic>? ?? const [];
});

final devicesProvider = FutureProvider<Map<String, dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const {};
  return ref.watch(apiClientProvider).get('/api/devices');
});

final automationsProvider = FutureProvider<List<dynamic>>((ref) async {
  final auth = ref.watch(authControllerProvider);
  if (!auth.isAuthenticated) return const [];
  final response =
      await ref.watch(apiClientProvider).get('/api/automations');
  return response['items'] as List<dynamic>? ?? const [];
});

Future<Map<String, dynamic>> createProject(
  WidgetRef ref, {
  required String name,
  required String path,
}) async {
  final response = await ref.read(apiClientProvider).post(
        '/api/projects',
        body: {'name': name, 'path': path},
      );
  ref.invalidate(projectsProvider);
  return response;
}

Future<void> deleteProject(WidgetRef ref, String projectId) async {
  await ref.read(apiClientProvider).delete('/api/projects/$projectId');
  ref.invalidate(projectsProvider);
}

Future<Map<String, dynamic>> reindexProject(
    WidgetRef ref, String projectId) async {
  final response = await ref
      .read(apiClientProvider)
      .post('/api/projects/$projectId/reindex');
  ref.invalidate(projectsProvider);
  return response;
}

Future<Map<String, dynamic>> projectTree(
  WidgetRef ref,
  String projectId, {
  String prefix = '',
}) {
  return ref.read(apiClientProvider).get(
        '/api/projects/$projectId/tree',
        query: {if (prefix.isNotEmpty) 'prefix': prefix},
      );
}

Future<Map<String, dynamic>> projectAnalysis(
    WidgetRef ref, String projectId) {
  return ref
      .read(apiClientProvider)
      .get('/api/projects/$projectId/analysis');
}

Future<Map<String, dynamic>> projectSearch(
  WidgetRef ref,
  String projectId,
  String query,
) {
  return ref.read(apiClientProvider).get(
        '/api/projects/$projectId/search',
        query: {'q': query},
      );
}

Future<Map<String, dynamic>> registerDevice(
  WidgetRef ref, {
  required String name,
  required String platform,
}) async {
  final response = await ref.read(apiClientProvider).post(
        '/api/devices/register',
        body: {'name': name, 'platform': platform},
      );
  ref.invalidate(devicesProvider);
  return response;
}

Future<Map<String, dynamic>> createAutomation(
  WidgetRef ref, {
  required String name,
  required Map<String, dynamic> trigger,
  required List<dynamic> actions,
  List<dynamic> conditions = const [],
}) async {
  final response = await ref.read(apiClientProvider).post(
        '/api/automations',
        body: {
          'name': name,
          'trigger': trigger,
          'conditions': conditions,
          'actions': actions,
        },
      );
  ref.invalidate(automationsProvider);
  return response;
}

Future<Map<String, dynamic>> updateAutomation(
  WidgetRef ref,
  String ruleId, {
  String? name,
  bool? enabled,
}) async {
  final response = await ref.read(apiClientProvider).patch(
        '/api/automations/$ruleId',
        body: {
          'name': ?name,
          'enabled': ?enabled,
        },
      );
  ref.invalidate(automationsProvider);
  return response;
}

Future<void> deleteAutomation(WidgetRef ref, String ruleId) async {
  await ref.read(apiClientProvider).delete('/api/automations/$ruleId');
  ref.invalidate(automationsProvider);
}

Future<Map<String, dynamic>> runAutomation(
    WidgetRef ref, String ruleId) async {
  final response = await ref
      .read(apiClientProvider)
      .post('/api/automations/$ruleId/run');
  ref.invalidate(automationsProvider);
  return response;
}

class SettingsState {
  final bool loading;
  final bool voiceMode;
  final bool sfx;
  final String? error;

  const SettingsState({
    this.loading = true,
    this.voiceMode = false,
    this.sfx = true,
    this.error,
  });

  SettingsState copyWith({
    bool? loading,
    bool? voiceMode,
    bool? sfx,
    String? error,
  }) =>
      SettingsState(
        loading: loading ?? this.loading,
        voiceMode: voiceMode ?? this.voiceMode,
        sfx: sfx ?? this.sfx,
        error: error,
      );
}

class SettingsController extends StateNotifier<SettingsState> {
  final ApiClient _api;

  SettingsController(this._api) : super(const SettingsState());

  Future<void> load() async {
    try {
      final data = await _api.get('/api/settings');
      state = SettingsState(
        loading: false,
        voiceMode: data['voice_mode'] == true,
        sfx: data['sfx'] != false,
      );
    } catch (e) {
      state = SettingsState(loading: false, error: '$e');
    }
  }

  Future<void> update({bool? voiceMode, bool? sfx}) async {
    final previous = state;
    state = state.copyWith(
      loading: false,
      voiceMode: voiceMode ?? state.voiceMode,
      sfx: sfx ?? state.sfx,
      error: null,
    );
    try {
      final data = await _api.patch(
        '/api/settings',
        body: {
          'voice_mode': ?voiceMode,
          'sfx': ?sfx,
        },
      );
      state = SettingsState(
        loading: false,
        voiceMode: data['voice_mode'] == true,
        sfx: data['sfx'] != false,
      );
    } catch (e) {
      state = previous.copyWith(error: '$e');
    }
  }
}

final settingsControllerProvider =
    StateNotifierProvider<SettingsController, SettingsState>((ref) {
  final controller = SettingsController(ref.watch(apiClientProvider));
  controller.load();
  return controller;
});
