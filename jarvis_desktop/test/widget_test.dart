import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:jarvise/app/theme/app_theme.dart';
import 'package:jarvise/core/models/conversation.dart';
import 'package:jarvise/core/models/message.dart';
import 'package:jarvise/core/providers.dart';
import 'package:jarvise/features/auth/login_page.dart';
import 'package:jarvise/shared/widgets/message_bubble.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('Message.fromApi maps backend rows', () {
    final message = Message.fromApi(
      {
        'id': 42,
        'conversation_id': 'conv1',
        'user_id': 'u1',
        'role': 'assistant',
        'content': 'hello',
        'channel': 'api',
        'ts': 1700000000.5,
        'metadata': {'k': 'v'},
      },
      'conv1',
    );
    expect(message.id, '42');
    expect(message.chatId, 'conv1');
    expect(message.isFromUser, isFalse);
    expect(message.content, 'hello');
    expect(message.metadata?['k'], 'v');
    expect(message.createdAt.millisecondsSinceEpoch,
        greaterThan(0));
  });

  test('Message.fromApi marks user role', () {
    final message = Message.fromApi(
      {'id': 1, 'role': 'user', 'content': 'hi', 'ts': 1.0},
      'conv1',
    );
    expect(message.isFromUser, isTrue);
  });

  test('Conversation.fromJson parses backend row', () {
    final conv = Conversation.fromJson({
      'id': 'abc',
      'user_id': 'u1',
      'title': 'General',
      'channel': 'telegram',
      'created_at': 1700000000.0,
      'updated_at': 1700000100.0,
      'archived': false,
    });
    expect(conv.id, 'abc');
    expect(conv.channel, 'telegram');
    expect(conv.displayTitle, 'General');
  });

  testWidgets('MessageBubble renders user and assistant text',
      (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.dark,
        home: Scaffold(
          body: Column(
            children: [
              MessageBubble(
                message: Message(
                  id: '1',
                  chatId: 'c1',
                  content: 'user says hi',
                  isFromUser: true,
                  createdAt: DateTime(2024, 1, 1, 12),
                ),
              ),
              MessageBubble(
                message: Message(
                  id: '2',
                  chatId: 'c1',
                  content: 'jarvis replies',
                  isFromUser: false,
                  createdAt: DateTime(2024, 1, 1, 12, 1),
                ),
              ),
            ],
          ),
        ),
      ),
    );
    expect(find.text('user says hi'), findsOneWidget);
    expect(find.text('jarvis replies'), findsOneWidget);
  });

  testWidgets('LoginPage renders pairing flow', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [sharedPreferencesProvider.overrideWithValue(prefs)],
        child: const MaterialApp(home: LoginPage()),
      ),
    );
    await tester.pump();
    expect(find.text('JARVIS'), findsOneWidget);
    expect(find.text('Подключить через Telegram'), findsOneWidget);
  });
}
