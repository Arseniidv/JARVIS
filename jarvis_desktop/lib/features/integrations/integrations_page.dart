import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Integrations — external service connections from the backend
/// Integration Runtime registry.
class IntegrationsPage extends ConsumerWidget {
  const IntegrationsPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final integrations = ref.watch(integrationsProvider);

    return JarvisPageFrame(
      title: 'Интеграции',
      subtitle: 'Подключённые внешние сервисы',
      child: integrations.when(
        loading: () => const JarvisLoadingView(label: 'Загрузка…'),
        error: (e, _) => JarvisErrorView(error: e),
        data: (items) {
          if (items.isEmpty) {
            return const JarvisEmptyState(
              icon: Icons.hub_outlined,
              title: 'Нет подключённых интеграций',
              subtitle:
                  'Gmail, Calendar, GitHub и другие сервисы подключаются '
                  'через OAuth — Runtime для этого в разработке (Phase C).',
            );
          }
          return ListView.separated(
            padding: const EdgeInsets.all(JarvisSpace.xl),
            itemCount: items.length,
            separatorBuilder: (_, _) =>
                const SizedBox(height: JarvisSpace.sm),
            itemBuilder: (context, index) =>
                _integrationCard(items[index]),
          );
        },
      ),
    );
  }

  Widget _integrationCard(dynamic raw) {
    final item = raw is Map<String, dynamic> ? raw : <String, dynamic>{};
    final status = '${item['status'] ?? 'unknown'}';
    return JarvisPanel(
      padding: const EdgeInsets.all(JarvisSpace.md),
      child: Row(
        children: [
          const Icon(Icons.hub_outlined,
              size: 18, color: AppTheme.textSecondary),
          const SizedBox(width: JarvisSpace.md),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${item['provider_id'] ?? item['id'] ?? 'Интеграция'}',
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w500,
                    color: AppTheme.textPrimary,
                  ),
                ),
                if ((item['scopes'] as List?)?.isNotEmpty == true)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(
                      (item['scopes'] as List).join(', '),
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppTheme.textMuted,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
            ),
          ),
          JarvisStatusDot(
            color: status == 'connected'
                ? AppTheme.success
                : AppTheme.warning,
            label: status,
          ),
        ],
      ),
    );
  }
}
