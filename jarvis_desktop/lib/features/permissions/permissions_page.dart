import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/models/jarvis_event.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Permissions — governance state and pending approvals with
/// approve/deny bound to the exact action (single-use, TTL-bound).
class PermissionsPage extends ConsumerStatefulWidget {
  const PermissionsPage({super.key});

  @override
  ConsumerState<PermissionsPage> createState() =>
      _PermissionsPageState();
}

class _PermissionsPageState extends ConsumerState<PermissionsPage> {
  String? _busyApprovalId;
  String? _decisionError;
  StreamSubscription<JarvisEvent>? _eventsSub;

  @override
  void initState() {
    super.initState();
    // Providers are app-lifetime cached: a transient failure (e.g. API
    // restart) would otherwise stick as a stale error forever.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      ref.invalidate(governanceStateProvider);
      ref.invalidate(governanceApprovalsProvider);
    });
    _eventsSub = ref
        .read(realtimeProvider.notifier)
        .events
        .listen(_onEvent);
  }

  @override
  void dispose() {
    _eventsSub?.cancel();
    super.dispose();
  }

  void _onEvent(JarvisEvent event) {
    if (event.type.startsWith('governance.')) {
      ref.invalidate(governanceApprovalsProvider);
      if (event.type == 'governance.approval.executed') {
        ref.invalidate(executionsProvider);
      }
    }
  }

  Future<void> _decide(String approvalId, {required bool approve}) async {
    if (_busyApprovalId != null) return;
    setState(() {
      _busyApprovalId = approvalId;
      _decisionError = null;
    });
    try {
      final response = await decideGovernanceApproval(
          ref, approvalId, approve: approve);
      final execution = response['execution'];
      if (mounted && execution is Map) {
        final summary = execution['summary'] as String? ??
            'Действие обработано';
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(summary)),
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() => _decisionError = 'Решение не применено: $e');
      }
    } finally {
      if (mounted) setState(() => _busyApprovalId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final governance = ref.watch(governanceStateProvider);
    final approvals = ref.watch(governanceApprovalsProvider);

    return JarvisPageFrame(
      title: 'Разрешения',
      subtitle: 'Governance: полномочия, подтверждения, аудит',
      child: ListView(
        padding: const EdgeInsets.all(JarvisSpace.xl),
        children: [
          const JarvisSectionLabel('Состояние governance'),
          const SizedBox(height: JarvisSpace.md),
          governance.when(
            loading: () => const JarvisLoadingView(),
            error: (e, _) => JarvisErrorView(error: e),
            data: (data) {
              final state = data['state'];
              return JarvisPanel(
                child: state is Map
                    ? Column(
                        children: [
                          for (final entry in state.entries)
                            JarvisKeyValue(
                              label: '${entry.key}',
                              value: _fmt(entry.value),
                            ),
                        ],
                      )
                    : const Text(
                        'Состояние недоступно',
                        style: TextStyle(
                            fontSize: 12, color: AppTheme.textMuted),
                      ),
              );
            },
          ),
          const SizedBox(height: JarvisSpace.xl),
          const JarvisSectionLabel('Ожидающие подтверждения'),
          const SizedBox(height: JarvisSpace.md),
          if (_decisionError != null)
            Padding(
              padding: const EdgeInsets.only(bottom: JarvisSpace.sm),
              child: Text(
                _decisionError!,
                style: const TextStyle(
                    fontSize: 12, color: AppTheme.error),
              ),
            ),
          approvals.when(
            loading: () => const JarvisLoadingView(),
            error: (e, _) => JarvisErrorView(error: e),
            data: (items) => items.isEmpty
                ? const Text(
                    'Нет ожидающих подтверждений.',
                    style: TextStyle(
                        fontSize: 12, color: AppTheme.textMuted),
                  )
                : Column(
                    children: [
                      for (final a in items)
                        _approvalCard(a as Map<String, dynamic>),
                    ],
                  ),
          ),
          const SizedBox(height: JarvisSpace.xl),
          const JarvisPanel(
            child: Text(
              'Подтверждение привязано к точному действию и его '
              'аргументам, одноразовое, с TTL. После «Разрешить» '
              'backend автоматически выполняет сохранённое действие '
              'и публикует результат в общий диалог.',
              style: TextStyle(
                  fontSize: 12, color: AppTheme.textMuted),
            ),
          ),
        ],
      ),
    );
  }

  Widget _approvalCard(Map<String, dynamic> approval) {
    final id = '${approval['approval_id']}';
    final busy = _busyApprovalId == id;
    final anyBusy = _busyApprovalId != null;
    return Padding(
      padding: const EdgeInsets.only(bottom: JarvisSpace.sm),
      child: JarvisPanel(
        padding: const EdgeInsets.all(JarvisSpace.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(
                  Icons.pending_actions_outlined,
                  size: 16,
                  color: AppTheme.warning,
                ),
                const SizedBox(width: JarvisSpace.md),
                Expanded(
                  child: Text(
                    _describe(approval),
                    style: const TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w500,
                      color: AppTheme.textPrimary,
                    ),
                  ),
                ),
              ],
            ),
            if (approval['expires_at'] != null)
              Padding(
                padding: const EdgeInsets.only(
                    left: 28, top: JarvisSpace.xs),
                child: Text(
                  'до ${approval['expires_at']}',
                  style: const TextStyle(
                      fontSize: 11, color: AppTheme.textMuted),
                ),
              ),
            const SizedBox(height: JarvisSpace.sm),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                TextButton(
                  onPressed: anyBusy ? null : () => _decide(id, approve: false),
                  child: const Text('Отклонить'),
                ),
                const SizedBox(width: JarvisSpace.sm),
                ElevatedButton(
                  onPressed: anyBusy ? null : () => _decide(id, approve: true),
                  child: busy
                      ? const SizedBox(
                          height: 14,
                          width: 14,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Text('Разрешить'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  String _describe(Map<String, dynamic> approval) {
    final context = approval['context'];
    if (context is Map && context['describe'] != null) {
      return '${context['describe']}';
    }
    return '${approval['action'] ?? 'Действие'}';
  }

  String _fmt(Object? value) {
    if (value == null) return '—';
    if (value is bool) return value ? 'да' : 'нет';
    return '$value';
  }
}
