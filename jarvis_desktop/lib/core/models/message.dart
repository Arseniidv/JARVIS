import 'package:equatable/equatable.dart';
import 'package:intl/intl.dart';

enum MessageType {
  text,
  markdown,
  code,
  attachment,
  voice,
  system,
  toolResult,
  toolCall,
}

class Message extends Equatable {
  final String id;
  final String chatId;
  final String content;
  final MessageType type;
  final bool isFromUser;
  final DateTime createdAt;
  final String? attachmentUrl;
  final String? attachmentName;
  final String? language;
  final Map<String, dynamic>? metadata;

  const Message({
    required this.id,
    required this.chatId,
    required this.content,
    this.type = MessageType.text,
    required this.isFromUser,
    required this.createdAt,
    this.attachmentUrl,
    this.attachmentName,
    this.language,
    this.metadata,
  });

  String get formattedTime =>
      DateFormat.Hm().format(createdAt.toLocal());

  Map<String, dynamic> toJson() => {
        'id': id,
        'chatId': chatId,
        'content': content,
        'type': type.index,
        'isFromUser': isFromUser,
        'createdAt': createdAt.toIso8601String(),
        'attachmentUrl': attachmentUrl,
        'attachmentName': attachmentName,
        'language': language,
        'metadata': metadata,
      };

  factory Message.fromJson(Map<String, dynamic> json) => Message(
        id: json['id'] as String,
        chatId: json['chatId'] as String,
        content: json['content'] as String,
        type: MessageType.values[json['type'] as int],
        isFromUser: json['isFromUser'] as bool,
        createdAt: DateTime.parse(json['createdAt'] as String),
        attachmentUrl: json['attachmentUrl'] as String?,
        attachmentName: json['attachmentName'] as String?,
        language: json['language'] as String?,
        metadata: json['metadata'] as Map<String, dynamic>?,
      );

  /// Maps a canonical backend message row
  /// ({id, conversation_id, user_id, role, content, channel, ts, metadata})
  /// to the UI model. `ts` is epoch seconds.
  factory Message.fromApi(Map<String, dynamic> json, String conversationId) {
    final ts = (json['ts'] as num?)?.toDouble() ?? 0;
    return Message(
      id: json['id'].toString(),
      chatId: conversationId,
      content: json['content'] as String? ?? '',
      type: MessageType.text,
      isFromUser: json['role'] == 'user',
      createdAt: DateTime.fromMillisecondsSinceEpoch(
        (ts * 1000).round(),
      ),
      metadata: json['metadata'] as Map<String, dynamic>?,
    );
  }

  @override
  List<Object?> get props => [
        id,
        chatId,
        content,
        type,
        isFromUser,
        createdAt,
        attachmentUrl,
        attachmentName,
        language,
        metadata,
      ];
}