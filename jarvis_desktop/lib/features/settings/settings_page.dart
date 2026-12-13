import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Settings — real user settings persisted via /api/settings.
class SettingsPage extends ConsumerWidget {
  const SettingsPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final settings = ref.watch(settingsControllerProvider);
    final serverUrl = ref.watch(serverUrlProvider);

    return JarvisPageFrame(
      title: 'Настройки',
      subtitle: 'Параметры аккаунта и подключения',
      child: ListView(
        padding: const EdgeInsets.all(JarvisSpace.xl),
        children: [
          const JarvisSectionLabel('Подключение'),
          const SizedBox(height: JarvisSpace.md),
          JarvisPanel(
            child: Column(
              children: [
                JarvisKeyValue(label: 'Сервер API', value: serverUrl),
                const SizedBox(height: JarvisSpace.sm),
                Align(
                  alignment: Alignment.centerLeft,
                  child: Text(
                    'Адрес сервера меняется на экране входа.',
                    style: const TextStyle(
                      fontSize: 11,
                      color: AppTheme.textMuted,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: JarvisSpace.xl),
          const JarvisSectionLabel('Предпочтения'),
          const SizedBox(height: JarvisSpace.md),
          JarvisPanel(
            child: Column(
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text(
                    'Голосовой режим',
                    style: TextStyle(fontSize: 13),
                  ),
                  subtitle: const Text(
                    'Голосовые ответы ассистента',
                    style: TextStyle(
                        fontSize: 11, color: AppTheme.textMuted),
                  ),
                  value: settings.voiceMode,
                  onChanged: (v) => ref
                      .read(settingsControllerProvider.notifier)
                      .update(voiceMode: v),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text(
                    'Звуковые эффекты',
                    style: TextStyle(fontSize: 13),
                  ),
                  value: settings.sfx,
                  onChanged: (v) => ref
                      .read(settingsControllerProvider.notifier)
                      .update(sfx: v),
                ),
                if (settings.error != null)
                  Padding(
                    padding: const EdgeInsets.only(top: JarvisSpace.sm),
                    child: Text(
                      settings.error!,
                      style: const TextStyle(
                          fontSize: 12, color: AppTheme.error),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: JarvisSpace.xl),
          const JarvisSectionLabel('Сессия'),
          const SizedBox(height: JarvisSpace.md),
          JarvisPanel(
            child: Row(
              children: [
                const Expanded(
                  child: Text(
                    'Выйти из аккаунта на этом устройстве',
                    style: TextStyle(fontSize: 13),
                  ),
                ),
                OutlinedButton(
                  onPressed: () => ref
                      .read(authControllerProvider.notifier)
                      .logout(),
                  child: const Text('Выйти'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
