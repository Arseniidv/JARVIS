import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import '../../core/models/conversation.dart';
import '../../core/models/jarvis_event.dart';
import '../../core/providers.dart';
import '../../shared/components/jarvis_components.dart';
import '../../shared/components/page_frame.dart';
import '../chat/chat_page.dart';

/// Assistant — conversation list + chat bound to the shared backend
/// conversations (same threads Telegram writes to).
class AssistantPage extends ConsumerStatefulWidget {
  const AssistantPage({super.key});

  @override
  ConsumerState<AssistantPage> createState() => _AssistantPageState();
}

class _AssistantPageState extends ConsumerState<AssistantPage> {
  String? _selectedConversationId;
  String _searchQuery = '';
  StreamSubscription<JarvisEvent>? _eventsSub;
  bool _creating = false;

  @override
  void initState() {
    super.initState();
    _eventsSub = ref
        .read(realtimeProvider.notifier)
        .events
        .listen((_) => invalidateAllChatData(ref));
  }

  @override
  void dispose() {
    _eventsSub?.cancel();
    super.dispose();
  }

  Future<void> _createConversation() async {
    if (_creating) return;
    setState(() => _creating = true);
    try {
      final created = await ref
          .read(apiClientProvider)
          .post('/api/conversations', body: {'title': ''});
      invalidateAllChatData(ref);
      final id = created['id'] as String?;
      if (id != null && mounted) {
        setState(() => _selectedConversationId = id);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Не удалось создать диалог: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _creating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final conversationsAsync = ref.watch(conversationsProvider);

    return JarvisPageFrame(
      title: 'Ассистент',
      subtitle: 'Общие диалоги с Telegram — одна память и контекст',
      actions: [
        OutlinedButton.icon(
          onPressed: _creating ? null : _createConversation,
          icon: const Icon(Icons.add, size: 16),
          label: const Text('Новый диалог'),
          style: OutlinedButton.styleFrom(
            padding: const EdgeInsets.symmetric(
                horizontal: 12, vertical: 8),
          ),
        ),
        const SizedBox(width: JarvisSpace.sm),
      ],
      child: conversationsAsync.when(
        loading: () => const JarvisLoadingView(label: 'Загрузка диалогов…'),
        error: (e, _) => JarvisErrorView(error: e),
        data: (conversations) {
          if (_selectedConversationId == null &&
              conversations.isNotEmpty) {
            _selectedConversationId = conversations.first.id;
          }
          final filtered = _filter(conversations);
          return Row(
            children: [
              _conversationPanel(filtered),
              VerticalDivider(
                width: 1,
                thickness: 1,
                color: AppTheme.borderSecondary,
              ),
              Expanded(
                child: _selectedConversationId == null
                    ? _emptyWorkspace()
                    : ChatPage(
                        conversationId: _selectedConversationId!),
              ),
            ],
          );
        },
      ),
    );
  }

  List<Conversation> _filter(List<Conversation> conversations) {
    if (_searchQuery.isEmpty) return conversations;
    final query = _searchQuery.toLowerCase();
    return conversations
        .where((c) => c.displayTitle.toLowerCase().contains(query))
        .toList();
  }

  Widget _conversationPanel(List<Conversation> conversations) {
    return SizedBox(
      width: 260,
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(JarvisSpace.md),
            child: TextField(
              onChanged: (q) => setState(() => _searchQuery = q),
              style: const TextStyle(fontSize: 13),
              decoration: const InputDecoration(
                hintText: 'Поиск по диалогам',
                prefixIcon: Icon(Icons.search, size: 16),
                isDense: true,
              ),
            ),
          ),
          Expanded(
            child: conversations.isEmpty
                ? const JarvisEmptyState(
                    icon: Icons.forum_outlined,
                    title: 'Диалогов пока нет',
                    subtitle:
                        'Создайте диалог — он будет общим для Telegram и desktop.',
                  )
                : ListView.builder(
                    itemCount: conversations.length,
                    itemBuilder: (context, index) {
                      final conv = conversations[index];
                      final selected =
                          conv.id == _selectedConversationId;
                      return ListTile(
                        dense: true,
                        selected: selected,
                        selectedTileColor:
                            AppTheme.surfaceSecondary,
                        title: Text(
                          conv.displayTitle,
                          style: const TextStyle(fontSize: 13),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(
                          conv.channel == 'telegram'
                              ? 'Telegram'
                              : 'JARVIS',
                          style: const TextStyle(
                              fontSize: 10, color: AppTheme.textMuted),
                        ),
                        onTap: () => setState(
                            () => _selectedConversationId = conv.id),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }

  Widget _emptyWorkspace() {
    return const JarvisEmptyState(
      icon: Icons.chat_bubble_outline,
      title: 'Выберите или создайте диалог',
      subtitle:
          'JARVIS помнит контекст из Telegram — начните разговор здесь.',
    );
  }
}
