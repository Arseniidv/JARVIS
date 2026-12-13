import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../activity/activity_page.dart';
import '../assistant/assistant_page.dart';
import '../automations/automations_page.dart';
import '../devices/devices_page.dart';
import '../integrations/integrations_page.dart';
import '../memory/memory_page.dart';
import '../overview/overview_page.dart';
import '../permissions/permissions_page.dart';
import '../projects/projects_page.dart';
import '../settings/settings_page.dart';
import '../tasks/tasks_page.dart';

enum JarvisSection {
  overview,
  assistant,
  tasks,
  projects,
  devices,
  automations,
  memory,
  integrations,
  activity,
  permissions,
  settings,
}

final shellSectionProvider =
    StateProvider<JarvisSection>((ref) => JarvisSection.overview);

/// Top-level application shell: navigation sidebar + central workspace
/// + optional context panel. All sections share the same backend session.
class JarvisShell extends ConsumerWidget {
  const JarvisShell({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final section = ref.watch(shellSectionProvider);
    final width = MediaQuery.of(context).size.width;
    final showContextPanel =
        section == JarvisSection.overview && width > 1100;

    return Scaffold(
      body: Row(
        children: [
          const _Sidebar(),
          VerticalDivider(
            width: 1,
            thickness: 1,
            color: AppTheme.borderSecondary,
          ),
          Expanded(child: _sectionContent(section)),
          if (showContextPanel) const _OverviewContextPanel(),
        ],
      ),
    );
  }

  Widget _sectionContent(JarvisSection section) {
    return switch (section) {
      JarvisSection.overview => const OverviewPage(),
      JarvisSection.assistant => const AssistantPage(),
      JarvisSection.tasks => const TasksPage(),
      JarvisSection.projects => const ProjectsPage(),
      JarvisSection.devices => const DevicesPage(),
      JarvisSection.automations => const AutomationsPage(),
      JarvisSection.memory => const MemoryPage(),
      JarvisSection.integrations => const IntegrationsPage(),
      JarvisSection.activity => const ActivityPage(),
      JarvisSection.permissions => const PermissionsPage(),
      JarvisSection.settings => const SettingsPage(),
    };
  }
}

class _Sidebar extends ConsumerWidget {
  const _Sidebar();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final section = ref.watch(shellSectionProvider);
    final auth = ref.watch(authControllerProvider);

    return Container(
      width: JarvisLayout.sidebarWidth,
      color: AppTheme.backgroundSecondary,
      child: Column(
        children: [
          _brand(),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.symmetric(vertical: JarvisSpace.sm),
              children: [
                _groupLabel('Действия'),
                _navItem(
                  ref,
                  section,
                  JarvisSection.assistant,
                  Icons.add_comment_outlined,
                  'Новый диалог',
                ),
                _groupLabel('Рабочее пространство'),
                _navItem(ref, section, JarvisSection.overview,
                    Icons.dashboard_outlined, 'Обзор'),
                _navItem(ref, section, JarvisSection.assistant,
                    Icons.chat_bubble_outline, 'Ассистент'),
                _navItem(ref, section, JarvisSection.tasks,
                    Icons.checklist, 'Задачи'),
                _navItem(ref, section, JarvisSection.projects,
                    Icons.folder_outlined, 'Проекты'),
                _navItem(ref, section, JarvisSection.devices,
                    Icons.computer_outlined, 'Устройства'),
                _navItem(ref, section, JarvisSection.automations,
                    Icons.bolt_outlined, 'Автоматизации'),
                _groupLabel('Интеллект'),
                _navItem(ref, section, JarvisSection.memory,
                    Icons.psychology_outlined, 'Память'),
                _navItem(ref, section, JarvisSection.integrations,
                    Icons.hub_outlined, 'Интеграции'),
                _navItem(ref, section, JarvisSection.activity,
                    Icons.history, 'Активность'),
                _groupLabel('Система'),
                _navItem(ref, section, JarvisSection.permissions,
                    Icons.verified_user_outlined, 'Разрешения'),
                _navItem(ref, section, JarvisSection.settings,
                    Icons.settings_outlined, 'Настройки'),
              ],
            ),
          ),
          _bottomBar(context, ref, auth),
        ],
      ),
    );
  }

  Widget _brand() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        JarvisSpace.lg,
        JarvisSpace.lg,
        JarvisSpace.lg,
        JarvisSpace.md,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: const [
          Text(
            'JARVIS',
            style: TextStyle(
              fontSize: 17,
              fontWeight: FontWeight.w700,
              letterSpacing: 2,
              color: AppTheme.textPrimary,
            ),
          ),
          SizedBox(height: JarvisSpace.xs),
          Text(
            'Персональная интеллектуальная среда',
            style: TextStyle(fontSize: 11, color: AppTheme.textMuted),
          ),
        ],
      ),
    );
  }

  Widget _groupLabel(String text) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        JarvisSpace.lg,
        JarvisSpace.md,
        JarvisSpace.lg,
        JarvisSpace.xs,
      ),
      child: JarvisSectionLabel(text),
    );
  }

  Widget _navItem(
    WidgetRef ref,
    JarvisSection current,
    JarvisSection target,
    IconData icon,
    String label, {
    bool planned = false,
  }) {
    return JarvisNavItem(
      icon: icon,
      label: label,
      selected: current == target,
      planned: planned,
      onTap: () => ref.read(shellSectionProvider.notifier).state = target,
    );
  }

  Widget _bottomBar(
    BuildContext context,
    WidgetRef ref,
    AuthState auth,
  ) {
    return Container(
      padding: const EdgeInsets.all(JarvisSpace.md),
      decoration: const BoxDecoration(
        border: Border(top: BorderSide(color: AppTheme.borderSecondary)),
      ),
      child: Column(
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 14,
                backgroundColor: AppTheme.surfaceSecondary,
                child: const Icon(
                  Icons.person_outline,
                  size: 15,
                  color: AppTheme.textSecondary,
                ),
              ),
              const SizedBox(width: JarvisSpace.sm),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      auth.displayName ?? 'Владелец',
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w500,
                        color: AppTheme.textPrimary,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    Consumer(
                      builder: (context, ref, _) {
                        final status = ref.watch(realtimeProvider);
                        final (color, label) = switch (status) {
                          RealtimeStatus.connected =>
                            (AppTheme.success, 'В сети'),
                          RealtimeStatus.connecting =>
                            (AppTheme.warning, 'Подключение…'),
                          RealtimeStatus.disconnected =>
                            (AppTheme.error, 'Нет связи'),
                        };
                        return JarvisStatusDot(color: color, label: label);
                      },
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Выйти',
                icon: const Icon(Icons.logout, size: 16),
                color: AppTheme.textMuted,
                onPressed: () =>
                    ref.read(authControllerProvider.notifier).logout(),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Right-hand context panel shown on Overview: real connection/system state.
class _OverviewContextPanel extends ConsumerWidget {
  const _OverviewContextPanel();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final serverUrl = ref.watch(serverUrlProvider);
    final dashboard = ref.watch(dashboardProvider);
    final stats = dashboard.valueOrNull?['statistics']
        as Map<String, dynamic>? ??
        const {};

    return Container(
      width: JarvisLayout.contextPanelWidth,
      decoration: const BoxDecoration(
        color: AppTheme.backgroundSecondary,
        border: Border(left: BorderSide(color: AppTheme.borderSecondary)),
      ),
      child: ListView(
        padding: const EdgeInsets.all(JarvisSpace.lg),
        children: [
          const JarvisSectionLabel('Состояние системы'),
          const SizedBox(height: JarvisSpace.md),
          JarvisPanel(
            padding: const EdgeInsets.all(JarvisSpace.md),
            child: Column(
              children: [
                JarvisKeyValue(label: 'Сервер', value: serverUrl),
                JarvisKeyValue(
                  label: 'Канал realtime',
                  value: switch (ref.watch(realtimeProvider)) {
                    RealtimeStatus.connected => 'WebSocket',
                    RealtimeStatus.connecting => 'Подключение…',
                    RealtimeStatus.disconnected => 'Нет связи',
                  },
                ),
                JarvisKeyValue(
                  label: 'Память',
                  value: '${stats['memories'] ?? '—'} записей',
                ),
                JarvisKeyValue(
                  label: 'Интеграции',
                  value: '${stats['integrations'] ?? '—'}',
                ),
                JarvisKeyValue(
                  label: 'Ожидают подтверждения',
                  value: '${stats['pending_approvals'] ?? '—'}',
                  valueColor: (stats['pending_approvals'] ?? 0) > 0
                      ? AppTheme.warning
                      : null,
                ),
              ],
            ),
          ),
          const SizedBox(height: JarvisSpace.lg),
          const JarvisSectionLabel('Устройство'),
          const SizedBox(height: JarvisSpace.md),
          const JarvisPanel(
            padding: EdgeInsets.all(JarvisSpace.md),
            child: Text(
              'Device Agent ещё не подключён. Управление устройством '
              'будет доступно после реализации Phase 4–5 backend runtime.',
              style: TextStyle(fontSize: 12, color: AppTheme.textMuted),
            ),
          ),
        ],
      ),
    );
  }
}
