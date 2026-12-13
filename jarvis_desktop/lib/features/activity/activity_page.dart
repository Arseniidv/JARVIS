import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/models/jarvis_event.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Activity — unified execution journal backed by /api/executions.
/// Live updates arrive over the WebSocket (execution.* events).
class ActivityPage extends ConsumerStatefulWidget {
  const ActivityPage({super.key});

  @override
  ConsumerState<ActivityPage> createState() => _ActivityPageState();
}

class _ActivityPageState extends ConsumerState<ActivityPage> {
  StreamSubscription<JarvisEvent>? _eventsSub;
  String? _busyCancelId;

  @override
  void initState() {
    super.initState();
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
    if (event.type.startsWith('execution.')) {
      ref.invalidate(executionsProvider);
    }
  }

  Future<void> _cancel(Map<String, dynamic> execution) async {
    final id = '${execution['execution_id']}';
    if (_busyCancelId != null) return;
    setState(() => _busyCancelId = id);
    try {
      final result = await cancelExecution(ref, id);
      if (mounted) {
        final verdict = result['status'] as String? ?? '';
        final message = switch (verdict) {
          'cancelled' => 'Операция отменена',
          'unsupported' =>
            'Отмена не поддерживается: ${result['reason'] ?? ''}',
          'already_finished' => 'Операция уже завершена',
          _ => 'Статус: $verdict',
        };
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(message)));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Не удалось отменить: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _busyCancelId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final executions = ref.watch(executionsProvider);

    return JarvisPageFrame(
      title: 'Активность',
      subtitle: 'Журнал выполнения операций JARVIS',
      child: executions.when(
        loading: () => const JarvisLoadingView(label: 'Загрузка…'),
        error: (e, _) => JarvisErrorView(error: e),
        data: (items) {
          if (items.isEmpty) {
            return const JarvisEmptyState(
              icon: Icons.history,
              title: 'Операций пока нет',
              subtitle:
                  'Каждый вызов инструмента JARVIS записывается сюда '
                  'с реальным статусом выполнения.',
            );
          }
          return ListView.separated(
            padding: const EdgeInsets.all(JarvisSpace.xl),
            itemCount: items.length,
            separatorBuilder: (_, _) =>
                const SizedBox(height: JarvisSpace.sm),
            itemBuilder: (context, index) =>
                _executionCard(items[index] as Map<String, dynamic>),
          );
        },
      ),
    );
  }

  Widget _executionCard(Map<String, dynamic> execution) {
    final status = '${execution['status'] ?? 'unknown'}';
    final cancellable = status == 'running' || status == 'queued';
    final busy = _busyCancelId == execution['execution_id'];

    return JarvisPanel(
      padding: const EdgeInsets.all(JarvisSpace.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              _statusBadge(status),
              const SizedBox(width: JarvisSpace.md),
              Expanded(
                child: Text(
                  '${execution['describe'] ?? execution['tool_name']}',
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w500,
                    color: AppTheme.textPrimary,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              if (cancellable)
                TextButton(
                  onPressed: busy || _busyCancelId != null
                      ? null
                      : () => _cancel(execution),
                  child: busy
                      ? const SizedBox(
                          height: 12,
                          width: 12,
                          child: CircularProgressIndicator(
                              strokeWidth: 2),
                        )
                      : const Text('Отменить',
                          style: TextStyle(fontSize: 12)),
                ),
            ],
          ),
          const SizedBox(height: JarvisSpace.xs),
          Text(
            '${execution['tool_name']}'
            '${execution['operation'] != null ? '.${execution['operation']}' : ''}'
            ' · ${_formatTime(execution['created_at'])}'
            '${execution['channel'] != null && '${execution['channel']}'.isNotEmpty ? ' · ${execution['channel']}' : ''}',
            style: const TextStyle(
                fontSize: 11, color: AppTheme.textMuted),
          ),
          if (execution['result_summary'] != null)
            Padding(
              padding: const EdgeInsets.only(top: JarvisSpace.xs),
              child: Text(
                '${execution['result_summary']}',
                style: const TextStyle(
                    fontSize: 12, color: AppTheme.textSecondary),
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
              ),
            ),
          if (execution['error'] != null)
            Padding(
              padding: const EdgeInsets.only(top: JarvisSpace.xs),
              child: Text(
                'Ошибка: ${execution['error']}',
                style: const TextStyle(
                    fontSize: 12, color: AppTheme.error),
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
              ),
            ),
          if (execution['approval_id'] != null)
            Padding(
              padding: const EdgeInsets.only(top: JarvisSpace.xs),
              child: Text(
                'approval: ${'${execution['approval_id']}'.substring(0, '${execution['approval_id']}'.length > 8 ? 8 : '${execution['approval_id']}'.length)}',
                style: const TextStyle(
                    fontSize: 10, color: AppTheme.textMuted),
              ),
            ),
        ],
      ),
    );
  }

  Widget _statusBadge(String status) {
    final (color, label) = switch (status) {
      'completed' => (AppTheme.success, 'completed'),
      'failed' => (AppTheme.error, 'failed'),
      'blocked' => (AppTheme.warning, 'blocked'),
      'running' => (AppTheme.textSecondary, 'running'),
      'queued' => (AppTheme.textMuted, 'queued'),
      'cancel_requested' => (AppTheme.warning, 'cancel_requested'),
      'cancelled' => (AppTheme.textMuted, 'cancelled'),
      'interrupted' => (AppTheme.error, 'interrupted'),
      _ => (AppTheme.textMuted, status),
    };
    return Container(
      padding: const EdgeInsets.symmetric(
          horizontal: JarvisSpace.sm, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(JarvisRadius.sm),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 10,
          fontWeight: FontWeight.w600,
          color: color,
        ),
      ),
    );
  }

  String _formatTime(dynamic ts) {
    final seconds = (ts as num?)?.toDouble();
    if (seconds == null) return '';
    final dt = DateTime.fromMillisecondsSinceEpoch(
        (seconds * 1000).round()).toLocal();
    return '${dt.hour.toString().padLeft(2, '0')}:'
        '${dt.minute.toString().padLeft(2, '0')}:'
        '${dt.second.toString().padLeft(2, '0')}';
  }
}
