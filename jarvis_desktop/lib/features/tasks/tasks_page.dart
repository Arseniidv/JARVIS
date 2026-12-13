import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Tasks — scheduled jobs exposed by /api/tasks.
/// Multi-step task orchestration (planner/executor) is Phase 6 and is
/// honestly marked as not yet available.
class TasksPage extends ConsumerWidget {
  const TasksPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final tasks = ref.watch(tasksProvider);

    return JarvisPageFrame(
      title: 'Задачи',
      subtitle: 'Запланированные задания и напоминания JARVIS',
      child: tasks.when(
        loading: () => const JarvisLoadingView(label: 'Загрузка задач…'),
        error: (e, _) => JarvisErrorView(error: e),
        data: (items) {
          if (items.isEmpty) {
            return const JarvisEmptyState(
              icon: Icons.checklist,
              title: 'Задач пока нет',
              subtitle:
                  'Создавайте напоминания и задания через бота — '
                  'они отображаются здесь.',
            );
          }
          return ListView.separated(
            padding: const EdgeInsets.all(JarvisSpace.xl),
            itemCount: items.length,
            separatorBuilder: (_, _) =>
                const SizedBox(height: JarvisSpace.sm),
            itemBuilder: (context, index) =>
                _taskCard(items[index]),
          );
        },
      ),
    );
  }

  Widget _taskCard(dynamic raw) {
    final job = raw is Map<String, dynamic> ? raw : <String, dynamic>{};
    final enabled = job['enabled'] != false;
    return JarvisPanel(
      padding: const EdgeInsets.all(JarvisSpace.md),
      child: Row(
        children: [
          Icon(
            enabled ? Icons.schedule : Icons.pause_circle_outline,
            size: 18,
            color: enabled ? AppTheme.textSecondary : AppTheme.textMuted,
          ),
          const SizedBox(width: JarvisSpace.md),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${job['title'] ?? job['text'] ?? job['id'] ?? 'Задача'}',
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w500,
                    color: AppTheme.textPrimary,
                  ),
                ),
                if (job['schedule'] != null ||
                    job['remind_at'] != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(
                      '${job['schedule'] ?? job['remind_at']}',
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppTheme.textMuted,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          JarvisStatusDot(
            color: enabled ? AppTheme.success : AppTheme.textMuted,
            label: enabled ? 'активна' : 'выключена',
          ),
        ],
      ),
    );
  }
}
