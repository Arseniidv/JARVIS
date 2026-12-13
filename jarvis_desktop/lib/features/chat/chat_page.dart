import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../core/models/jarvis_event.dart';
import '../../core/providers.dart';
import '../../shared/widgets/composer.dart';
import '../../shared/widgets/message_bubble.dart';

/// Chat surface bound to one canonical conversation. Messages come from
/// the shared backend store; realtime events trigger refreshes.
class ChatPage extends ConsumerStatefulWidget {
  final String conversationId;

  const ChatPage({super.key, required this.conversationId});

  @override
  ConsumerState<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends ConsumerState<ChatPage> {
  final ScrollController _scrollController = ScrollController();
  StreamSubscription<JarvisEvent>? _eventsSub;
  bool _sending = false;
  String? _sendError;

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
    _scrollController.dispose();
    super.dispose();
  }

  void _onEvent(JarvisEvent event) {
    if (!mounted) return;
    final convId = event.conversationId;
    if (convId != null && convId != widget.conversationId) return;
    switch (event.type) {
      case 'assistant.response.completed':
      case 'assistant.response.failed':
        invalidateAllChatData(ref);
        _scrollToBottom();
    }
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _send(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty || _sending) return;
    setState(() {
      _sending = true;
      _sendError = null;
    });
    try {
      await ref.read(apiClientProvider).post(
            '/api/conversations/${widget.conversationId}/messages',
            body: {'text': trimmed},
          );
      invalidateAllChatData(ref);
      _scrollToBottom();
    } catch (e) {
      if (mounted) setState(() => _sendError = 'Ошибка отправки: $e');
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final messagesAsync =
        ref.watch(messagesProvider(widget.conversationId));

    return Column(
      children: [
        Expanded(
          child: messagesAsync.when(
            loading: () => const Center(
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
            error: (error, _) => Center(
              child: Text(
                'Не удалось загрузить сообщения: $error',
                style: const TextStyle(color: AppTheme.error),
              ),
            ),
            data: (messages) {
              if (messages.isEmpty && !_sending) {
                return const _EmptyChat();
              }
              return ListView.builder(
                controller: _scrollController,
                padding: const EdgeInsets.symmetric(vertical: 16),
                itemCount: messages.length + (_sending ? 1 : 0),
                itemBuilder: (context, index) {
                  if (index >= messages.length) {
                    return const _PendingBubble();
                  }
                  return MessageBubble(message: messages[index]);
                },
              );
            },
          ),
        ),
        if (_sendError != null)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Align(
              alignment: Alignment.centerLeft,
              child: Text(
                _sendError!,
                style: const TextStyle(
                  fontSize: 12,
                  color: AppTheme.error,
                ),
              ),
            ),
          ),
        Composer(
          onSend: _send,
          onAttach: null,
          onVoice: null,
        ),
      ],
    );
  }
}

class _EmptyChat extends StatelessWidget {
  const _EmptyChat();

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(
            Icons.chat_bubble_outline,
            size: 56,
            color: AppTheme.textMuted,
          ),
          const SizedBox(height: 12),
          const Text(
            'Начните разговор — JARVIS помнит контекст из Telegram.',
            style: TextStyle(fontSize: 14, color: AppTheme.textSecondary),
          ),
        ],
      ),
    );
  }
}

class _PendingBubble extends StatelessWidget {
  const _PendingBubble();

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(left: 12, right: 60, top: 6, bottom: 6),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: AppTheme.surfaceElevated,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: AppTheme.divider),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const SizedBox(
              width: 14,
              height: 14,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
            const SizedBox(width: 10),
            Text(
              'JARVIS обрабатывает запрос…',
              style: TextStyle(fontSize: 13, color: AppTheme.textMuted),
            ),
          ],
        ),
      ),
    );
  }
}
