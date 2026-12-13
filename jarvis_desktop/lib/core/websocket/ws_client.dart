import 'dart:convert';

import 'dart:async';

import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:jarvise/core/auth/auth_service.dart';
import 'package:jarvise/core/errors/app_exception.dart';

typedef MessageHandler = void Function(Map<String, dynamic> data);

class WsClient {
  WebSocketChannel? _channel;
  StreamSubscription? _subscription;
  final MessageHandler onMessage;
  final AuthService _authService;
  final String baseUrl;
  final void Function()? onDisconnected;

  bool get isConnected => _channel != null;

  WsClient({
    required this.baseUrl,
    required this._authService,
    required this.onMessage,
    this.onDisconnected,
  });

  Future<void> connect() async {
    if (isConnected) return;
    final token = _authService.token;
    if (token == null) {
      throw AuthException(message: 'No auth token', code: 'NO_TOKEN');
    }

    final wsBase = baseUrl
        .replaceFirst('https://', 'wss://')
        .replaceFirst('http://', 'ws://');
    final uri = Uri.parse('$wsBase/api/ws?token=$token');
    _channel = WebSocketChannel.connect(uri);
    _subscription = _channel!.stream.listen(
      (data) {
        try {
          final json = _decode(data);
          onMessage(json);
        } catch (e) {
          // Malformed message - skip
        }
      },
      onError: (error) {
        _handleClosed();
      },
      onDone: _handleClosed,
      cancelOnError: true,
    );
  }

  void _handleClosed() {
    final wasConnected = _channel != null;
    _subscription = null;
    _channel = null;
    if (wasConnected) {
      onDisconnected?.call();
    }
  }

  void disconnect() {
    _subscription?.cancel();
    _channel?.sink.close();
    _channel = null;
    _subscription = null;
  }

  void send(Map<String, dynamic> data) {
    if (_channel == null) {
      throw AppException(message: 'WebSocket not connected', code: 'WS_CLOSED');
    }
    _channel!.sink.add(_encode(data));
  }

  dynamic _decode(dynamic data) {
    if (data is String) return _decodeJsonString(data);
    return data;
  }

  Map<String, dynamic> _decodeJsonString(String s) {
    return jsonDecode(s) as Map<String, dynamic>;
  }

  String _encode(Map<String, dynamic> data) {
    return jsonEncode(data);
  }
}