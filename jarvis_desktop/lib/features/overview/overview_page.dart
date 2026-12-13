import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Overview — real system state from /api/dashboard, /api/tasks,
/// /api/approvals and the realtime channel. No decorative metrics.
class OverviewPage extends ConsumerWidget {
  const OverviewPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dashboard = ref.watch(dashboardProvider);
    final tasks = ref.watch(tasksProvider);
    final approvals = ref.watch(approvalsProvider);

    return JarvisPageFrame(
      title: 'Обзор',
      subtitle: 'Состояние JARVIS и текущая активность',
      child: ListView(
        padding: const EdgeInsets.all(JarvisSpace.xl),
        children: [
          _statusRow(ref),
          const SizedBox(height: JarvisSpace.lg),
          dashboard.when(
            loading: () => const JarvisLoadingView(label: 'Загрузка состояния…'),
            error: (e, _) => JarvisErrorView(error: e),
            data: (data) => _statsGrid(data),
          ),
          const SizedBox(height: JarvisSpace.xl),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: _activeTasks(tasks)),
              const SizedBox(width: JarvisSpace.lg),
              Expanded(child: _pendingApprovals(approvals)),
            ],
          ),
        ],
      ),
    );
  }

  Widget _statusRow(WidgetRef ref) {
    final realtime = ref.watch(realtimeProvider);
    return Wrap(
      spacing: JarvisSpace.lg,
      runSpacing: JarvisSpace.sm,
      children: [
        JarvisStatusDot(
          color: switch (realtime) {
            RealtimeStatus.connected => AppTheme.success,
            RealtimeStatus.connecting => AppTheme.warning,
            RealtimeStatus.disconnected => AppTheme.error,
          },
          label: switch (realtime) {
            RealtimeStatus.connected => 'Realtime: онлайн',
            RealtimeStatus.connecting => 'Realtime: подключение',
            RealtimeStatus.disconnected => 'Realtime: нет связи',
          },
        ),
        const JarvisStatusDot(color: AppTheme.success, label: 'Backend API'),
      ],
    );
  }

  Widget _statsGrid(Map<String, dynamic> data) {
    final stats = data['statistics'] as Map<String, dynamic>? ?? const {};
    int v(String key) => (stats[key] as num?)?.toInt() ?? 0;
    return Wrap(
      spacing: JarvisSpace.md,
      runSpacing: JarvisSpace.md,
      children: [
        _statCard('Записей памяти', v('memories')),
        _statCard('Интеграций', v('integrations')),
        _statCard('Активных задач', v('active_tasks')),
        _statCard('Ожидают подтверждения', v('pending_approvals')),
        _statCard('Напоминаний', v('reminders')),
      ],
    );
  }

  Widget _statCard(String label, int value) {
    return SizedBox(
      width: 180,
      child: JarvisPanel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '$value',
              style: const TextStyle(
                fontSize: 26,
                fontWeight: FontWeight.w600,
                color: AppTheme.textPrimary,
              ),
            ),
            const SizedBox(height: JarvisSpace.xs),
            Text(
              label,
              style: const TextStyle(
                fontSize: 12,
                color: AppTheme.textMuted,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _activeTasks(AsyncValue<List<dynamic>> tasks) {
    return JarvisPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const JarvisSectionLabel('Активные задачи'),
          const SizedBox(height: JarvisSpace.md),
          tasks.when(
            loading: () => const JarvisLoadingView(),
            error: (e, _) => Text('$e',
                style: const TextStyle(color: AppTheme.error)),
            data: (items) {
              final active = items
                  .where((j) => j is Map && j['enabled'] != false)
                  .toList();
              if (active.isEmpty) {
                return const Text(
                  'Нет активных задач. Оркестратор многоэтапных '
                  'задач пока не реализован — появится в Phase 6.',
                  style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
                );
              }
              return Column(
                children: [
                  for (final job in active.take(5))
                    _taskRow(job as Map<String, dynamic>),
                ],
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _taskRow(Map<String, dynamic> job) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: JarvisSpace.xs),
      child: Row(
        children: [
          const Icon(Icons.schedule,
              size: 14, color: AppTheme.textMuted),
          const SizedBox(width: JarvisSpace.sm),
          Expanded(
            child: Text(
              '${job['title'] ?? job['text'] ?? job['id'] ?? 'Задача'}',
              style: const TextStyle(fontSize: 13),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
          Text(
            job['enabled'] == false ? 'выкл' : 'вкл',
            style: const TextStyle(fontSize: 11, color: AppTheme.textMuted),
          ),
        ],
      ),
    );
  }

  Widget _pendingApprovals(AsyncValue<List<dynamic>> approvals) {
    return JarvisPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const JarvisSectionLabel('Ожидают подтверждения'),
          const SizedBox(height: JarvisSpace.md),
          approvals.when(
            loading: () => const JarvisLoadingView(),
            error: (e, _) => Text('$e',
                style: const TextStyle(color: AppTheme.error)),
            data: (items) {
              if (items.isEmpty) {
                return const Text(
                  'Нет ожидающих подтверждений.',
                  style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
                );
              }
              return Column(
                children: [
                  for (final a in items.take(5))
                    Padding(
                      padding: const EdgeInsets.symmetric(
                          vertical: JarvisSpace.xs),
                      child: Text(
                        '${a is Map ? (a['action'] ?? a['id'] ?? 'Действие') : a}',
                        style: const TextStyle(fontSize: 13),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                ],
              );
            },
          ),
        ],
      ),
    );
  }
}

