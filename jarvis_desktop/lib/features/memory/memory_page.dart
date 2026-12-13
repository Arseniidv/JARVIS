import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';

/// Memory — personal facts from the shared backend memory service.
class MemoryPage extends ConsumerStatefulWidget {
  const MemoryPage({super.key});

  @override
  ConsumerState<MemoryPage> createState() => _MemoryPageState();
}

class _MemoryPageState extends ConsumerState<MemoryPage> {
  final _controller = TextEditingController();
  bool _adding = false;
  String? _error;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _add() async {
    final text = _controller.text.trim();
    if (text.isEmpty || _adding) return;
    setState(() {
      _adding = true;
      _error = null;
    });
    try {
      await ref
          .read(apiClientProvider)
          .post('/api/memory', body: {'text': text});
      _controller.clear();
      ref.invalidate(memoryProvider);
    } catch (e) {
      setState(() => _error = 'Не удалось сохранить: $e');
    } finally {
      if (mounted) setState(() => _adding = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final memory = ref.watch(memoryProvider);

    return JarvisPageFrame(
      title: 'Память',
      subtitle: 'Долговременные факты и знания JARVIS',
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(JarvisSpace.lg),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _controller,
                    style: const TextStyle(fontSize: 13),
                    decoration: const InputDecoration(
                      hintText: 'Запомнить: …',
                      isDense: true,
                    ),
                    onSubmitted: (_) => _add(),
                  ),
                ),
                const SizedBox(width: JarvisSpace.sm),
                OutlinedButton(
                  onPressed: _adding ? null : _add,
                  child: const Text('Сохранить'),
                ),
              ],
            ),
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.symmetric(
                  horizontal: JarvisSpace.lg),
              child: Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  _error!,
                  style:
                      const TextStyle(fontSize: 12, color: AppTheme.error),
                ),
              ),
            ),
          Expanded(
            child: memory.when(
              loading: () =>
                  const JarvisLoadingView(label: 'Загрузка памяти…'),
              error: (e, _) => JarvisErrorView(error: e),
              data: (items) {
                if (items.isEmpty) {
                  return const JarvisEmptyState(
                    icon: Icons.psychology_outlined,
                    title: 'Память пуста',
                    subtitle:
                        'JARVIS запоминает факты автоматически из диалогов '
                        'и по прямым командам.',
                  );
                }
                return ListView.separated(
                  padding: const EdgeInsets.fromLTRB(
                    JarvisSpace.xl,
                    0,
                    JarvisSpace.xl,
                    JarvisSpace.xl,
                  ),
                  itemCount: items.length,
                  separatorBuilder: (_, _) =>
                      const SizedBox(height: JarvisSpace.sm),
                  itemBuilder: (context, index) {
                    final item = items[index];
                    final text = item is Map
                        ? '${item['text'] ?? item['id'] ?? ''}'
                        : '$item';
                    return JarvisPanel(
                      padding: const EdgeInsets.all(JarvisSpace.md),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Icon(Icons.circle,
                              size: 6, color: AppTheme.textMuted),
                          const SizedBox(width: JarvisSpace.md),
                          Expanded(
                            child: Text(
                              text,
                              style: const TextStyle(
                                  fontSize: 13, height: 1.4),
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}
