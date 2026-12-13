import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Automations — trigger → conditions → actions rules with manual run,
/// enable toggle and run history count.
class AutomationsPage extends ConsumerStatefulWidget {
  const AutomationsPage({super.key});

  @override
  ConsumerState<AutomationsPage> createState() =>
      _AutomationsPageState();
}

class _AutomationsPageState extends ConsumerState<AutomationsPage> {
  String? _busyId;

  Future<void> _create() async {
    final created = await showDialog<bool>(
      context: context,
      builder: (_) => const _AutomationFormDialog(),
    );
    if (created == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Сценарий создан')),
      );
    }
  }

  Future<void> _toggle(Map<String, dynamic> rule) async {
    final id = '${rule['id']}';
    setState(() => _busyId = id);
    try {
      await updateAutomation(
        ref, id, enabled: !(rule['enabled'] == true),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _busyId = null);
    }
  }

  Future<void> _run(Map<String, dynamic> rule) async {
    final id = '${rule['id']}';
    setState(() => _busyId = id);
    try {
      final result = await runAutomation(ref, id);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              result['status'] == 'completed'
                  ? 'Сценарий выполнен'
                  : 'Статус: ${result['status']}',
            ),
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка запуска: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _busyId = null);
    }
  }

  Future<void> _delete(Map<String, dynamic> rule) async {
    try {
      await deleteAutomation(ref, '${rule['id']}');
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка удаления: $e')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final automations = ref.watch(automationsProvider);

    return JarvisPageFrame(
      title: 'Автоматизации',
      subtitle: 'Сценарии: триггер → условия → действия',
      actions: [
        OutlinedButton.icon(
          onPressed: _create,
          icon: const Icon(Icons.add, size: 16),
          label: const Text('Создать'),
        ),
      ],
      child: automations.when(
        loading: () => const JarvisLoadingView(label: 'Загрузка…'),
        error: (e, _) => JarvisErrorView(error: e),
        data: (items) {
          if (items.isEmpty) {
            return JarvisEmptyState(
              icon: Icons.bolt_outlined,
              title: 'Нет сценариев',
              subtitle:
                  'Создайте правило: триггер (интервал или ежедневное '
                  'время) → условия → действия (сообщение в диалог, '
                  'уведомление или вызов инструмента).',
              action: OutlinedButton(
                onPressed: _create,
                child: const Text('Создать сценарий'),
              ),
            );
          }
          return ListView.separated(
            padding: const EdgeInsets.all(JarvisSpace.xl),
            itemCount: items.length,
            separatorBuilder: (_, _) =>
                const SizedBox(height: JarvisSpace.sm),
            itemBuilder: (context, index) =>
                _ruleCard(items[index] as Map<String, dynamic>),
          );
        },
      ),
    );
  }

  Widget _ruleCard(Map<String, dynamic> rule) {
    final id = '${rule['id']}';
    final enabled = rule['enabled'] == true;
    final busy = _busyId == id;
    final trigger = (rule['trigger'] as Map?) ?? const {};
    final actions = (rule['actions'] as List?) ?? const [];

    return JarvisPanel(
      padding: const EdgeInsets.all(JarvisSpace.md),
      child: Row(
        children: [
          Switch(
            value: enabled,
            onChanged: busy ? null : (_) => _toggle(rule),
          ),
          const SizedBox(width: JarvisSpace.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${rule['name']}',
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: enabled
                        ? AppTheme.textPrimary
                        : AppTheme.textMuted,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  '${_triggerLabel(trigger)} → '
                  '${actions.map((a) => '${(a as Map)['type']}').join(', ')}'
                  ' · запусков: ${rule['run_count'] ?? 0}',
                  style: const TextStyle(
                      fontSize: 11, color: AppTheme.textMuted),
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: 'Тестовый запуск',
            icon: busy
                ? const SizedBox(
                    height: 14,
                    width: 14,
                    child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.play_arrow, size: 18),
            onPressed: busy ? null : () => _run(rule),
          ),
          IconButton(
            tooltip: 'Удалить',
            icon: const Icon(Icons.delete_outline,
                size: 16, color: AppTheme.error),
            onPressed: () => _delete(rule),
          ),
        ],
      ),
    );
  }

  String _triggerLabel(Map<dynamic, dynamic> trigger) {
    return switch (trigger['type']) {
      'interval' => 'каждые ${trigger['seconds']}с',
      'daily' => 'ежедневно ${trigger['time'] ?? ''}',
      _ => 'вручную',
    };
  }
}

/// Creation dialog: name, trigger (manual/interval/daily), one action
/// (message into conversation or WS notify) with {now}/{date} placeholders.
class _AutomationFormDialog extends ConsumerStatefulWidget {
  const _AutomationFormDialog();

  @override
  ConsumerState<_AutomationFormDialog> createState() =>
      _AutomationFormDialogState();
}

class _AutomationFormDialogState
    extends ConsumerState<_AutomationFormDialog> {
  final _nameCtrl = TextEditingController();
  final _paramCtrl = TextEditingController(text: '3600');
  final _textCtrl = TextEditingController();
  String _triggerType = 'interval';
  String _actionType = 'message';
  bool _saving = false;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _paramCtrl.dispose();
    _textCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final name = _nameCtrl.text.trim();
    final text = _textCtrl.text.trim();
    if (name.isEmpty || text.isEmpty || _saving) return;
    setState(() => _saving = true);

    final Map<String, dynamic> trigger;
    switch (_triggerType) {
      case 'interval':
        final seconds = int.tryParse(_paramCtrl.text.trim()) ?? 3600;
        trigger = {'type': 'interval', 'seconds': seconds};
      case 'daily':
        trigger = {
          'type': 'daily',
          'time': _paramCtrl.text.trim().isEmpty
              ? '09:00'
              : _paramCtrl.text.trim(),
        };
      default:
        trigger = {'type': 'manual'};
    }

    try {
      await createAutomation(
        ref,
        name: name,
        trigger: trigger,
        actions: [
          {'type': _actionType, 'text': text},
        ],
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (e) {
      if (mounted) {
        setState(() => _saving = false);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Ошибка: $e')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final paramHint = switch (_triggerType) {
      'interval' => 'интервал, секунд (3600 = час)',
      'daily' => 'время HH:MM (09:00)',
      _ => 'не используется',
    };
    return AlertDialog(
      title: const Text('Новый сценарий'),
      content: SizedBox(
        width: 420,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            TextField(
              controller: _nameCtrl,
              decoration: const InputDecoration(
                labelText: 'Название',
                isDense: true,
              ),
            ),
            const SizedBox(height: JarvisSpace.md),
            DropdownButtonFormField<String>(
              initialValue: _triggerType,
              decoration: const InputDecoration(
                labelText: 'Триггер',
                isDense: true,
              ),
              items: const [
                DropdownMenuItem(
                    value: 'interval', child: Text('По интервалу')),
                DropdownMenuItem(
                    value: 'daily', child: Text('Ежедневно')),
                DropdownMenuItem(
                    value: 'manual', child: Text('Только вручную')),
              ],
              onChanged: (v) =>
                  setState(() => _triggerType = v ?? 'manual'),
            ),
            if (_triggerType != 'manual')
              Padding(
                padding: const EdgeInsets.only(top: JarvisSpace.sm),
                child: TextField(
                  controller: _paramCtrl,
                  decoration: InputDecoration(
                    labelText: paramHint,
                    isDense: true,
                  ),
                ),
              ),
            const SizedBox(height: JarvisSpace.md),
            DropdownButtonFormField<String>(
              initialValue: _actionType,
              decoration: const InputDecoration(
                labelText: 'Действие',
                isDense: true,
              ),
              items: const [
                DropdownMenuItem(
                    value: 'message',
                    child: Text('Запись в диалог')),
                DropdownMenuItem(
                    value: 'notify', child: Text('Уведомление')),
              ],
              onChanged: (v) =>
                  setState(() => _actionType = v ?? 'message'),
            ),
            const SizedBox(height: JarvisSpace.sm),
            TextField(
              controller: _textCtrl,
              maxLines: 3,
              decoration: const InputDecoration(
                labelText: 'Текст (можно {now}, {date}, {weekday})',
                isDense: true,
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.of(context).pop(),
          child: const Text('Отмена'),
        ),
        ElevatedButton(
          onPressed: _saving ? null : _submit,
          child: _saving
              ? const SizedBox(
                  height: 14,
                  width: 14,
                  child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Создать'),
        ),
      ],
    );
  }
}
