import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Devices — registered devices (built-in local host + remote agents)
/// with heartbeat-derived online status and capability lists.
class DevicesPage extends ConsumerStatefulWidget {
  const DevicesPage({super.key});

  @override
  ConsumerState<DevicesPage> createState() => _DevicesPageState();
}

class _DevicesPageState extends ConsumerState<DevicesPage> {
  Future<void> _registerAgent() async {
    final nameCtrl = TextEditingController();
    final platformCtrl = TextEditingController(text: 'macos');
    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Зарегистрировать устройство'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: nameCtrl,
              decoration: const InputDecoration(
                labelText: 'Название',
                isDense: true,
              ),
            ),
            const SizedBox(height: JarvisSpace.sm),
            TextField(
              controller: platformCtrl,
              decoration: const InputDecoration(
                labelText: 'Платформа',
                hintText: 'macos / linux / windows',
                isDense: true,
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Отмена'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Добавить'),
          ),
        ],
      ),
    );
    if (result != true || !mounted) return;
    try {
      final device = await registerDevice(
        ref,
        name: nameCtrl.text.trim(),
        platform: platformCtrl.text.trim(),
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Устройство зарегистрировано. Токен для heartbeat: '
              '${device['token']}',
            ),
            duration: const Duration(seconds: 8),
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка регистрации: $e')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final devices = ref.watch(devicesProvider);

    return JarvisPageFrame(
      title: 'Устройства',
      subtitle: 'Device Control — компьютеры под управлением JARVIS',
      actions: [
        OutlinedButton.icon(
          onPressed: _registerAgent,
          icon: const Icon(Icons.add, size: 16),
          label: const Text('Добавить агента'),
        ),
      ],
      child: devices.when(
        loading: () => const JarvisLoadingView(label: 'Загрузка…'),
        error: (e, _) => JarvisErrorView(error: e),
        data: (data) {
          final items = (data['items'] as List?) ?? const [];
          final capabilities =
              (data['capabilities'] as Map?)?['local'] as List? ??
                  const [];
          if (items.isEmpty) {
            return const JarvisEmptyState(
              icon: Icons.computer_outlined,
              title: 'Нет устройств',
              subtitle:
                  'Локальный Mac с computer_* инструментами появится '
                  'здесь автоматически.',
            );
          }
          return ListView(
            padding: const EdgeInsets.all(JarvisSpace.xl),
            children: [
              for (final d in items)
                _deviceCard(d as Map<String, dynamic>),
              const SizedBox(height: JarvisSpace.xl),
              const JarvisSectionLabel('Возможности локального устройства'),
              const SizedBox(height: JarvisSpace.md),
              JarvisPanel(
                padding: const EdgeInsets.all(JarvisSpace.md),
                child: Wrap(
                  spacing: JarvisSpace.sm,
                  runSpacing: JarvisSpace.xs,
                  children: [
                    for (final cap in capabilities)
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: JarvisSpace.sm, vertical: 3),
                        decoration: BoxDecoration(
                          color: AppTheme.surfaceSecondary,
                          borderRadius:
                              BorderRadius.circular(JarvisRadius.sm),
                        ),
                        child: Text(
                          '$cap',
                          style: const TextStyle(
                            fontSize: 11,
                            color: AppTheme.textSecondary,
                            fontFamily: 'monospace',
                          ),
                        ),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: JarvisSpace.md),
              const JarvisPanel(
                child: Text(
                  'Все computer_* действия проходят через Governance: '
                  'часть требует подтверждения в «Разрешениях», '
                  'результаты видны в «Активности». Удалённые агенты '
                  'онлайн, пока шлют heartbeat (окно 120 с).',
                  style: TextStyle(
                      fontSize: 12, color: AppTheme.textMuted),
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _deviceCard(Map<String, dynamic> device) {
    final online = device['online'] == true;
    final isLocal = device['kind'] == 'local';
    final caps = (device['capabilities'] as List?) ?? const [];

    return Padding(
      padding: const EdgeInsets.only(bottom: JarvisSpace.sm),
      child: JarvisPanel(
        padding: const EdgeInsets.all(JarvisSpace.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  isLocal
                      ? Icons.laptop_mac
                      : Icons.dns_outlined,
                  size: 18,
                  color: online
                      ? AppTheme.success
                      : AppTheme.textMuted,
                ),
                const SizedBox(width: JarvisSpace.md),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${device['name']}',
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: AppTheme.textPrimary,
                        ),
                      ),
                      Text(
                        '${isLocal ? 'этот Mac (API host)' : 'агент'}'
                        '${device['platform'] != null && '${device['platform']}'.isNotEmpty ? ' · ${device['platform']}' : ''}',
                        style: const TextStyle(
                            fontSize: 11,
                            color: AppTheme.textMuted),
                      ),
                    ],
                  ),
                ),
                _onlineBadge(online),
              ],
            ),
            if (caps.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(
                    left: 34, top: JarvisSpace.xs),
                child: Text(
                  '${caps.length} capabilities: '
                  '${caps.take(4).join(', ')}'
                  '${caps.length > 4 ? '…' : ''}',
                  style: const TextStyle(
                      fontSize: 11, color: AppTheme.textMuted),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _onlineBadge(bool online) {
    return Container(
      padding: const EdgeInsets.symmetric(
          horizontal: JarvisSpace.sm, vertical: 2),
      decoration: BoxDecoration(
        color: (online ? AppTheme.success : AppTheme.textMuted)
            .withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(JarvisRadius.sm),
        border: Border.all(
          color: (online ? AppTheme.success : AppTheme.textMuted)
              .withValues(alpha: 0.4),
        ),
      ),
      child: Text(
        online ? 'online' : 'offline',
        style: TextStyle(
          fontSize: 10,
          fontWeight: FontWeight.w600,
          color: online ? AppTheme.success : AppTheme.textMuted,
        ),
      ),
    );
  }
}
