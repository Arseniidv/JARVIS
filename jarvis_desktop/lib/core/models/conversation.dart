import 'package:equatable/equatable.dart';

/// A canonical JARVIS conversation shared across channels
/// (Telegram, desktop, …). Mirrors the backend `conversations` row.
class Conversation extends Equatable {
  final String id;
  final String userId;
  final String title;
  final String channel;
  final DateTime createdAt;
  final DateTime updatedAt;
  final bool archived;

  const Conversation({
    required this.id,
    required this.userId,
    required this.title,
    required this.channel,
    required this.createdAt,
    required this.updatedAt,
    this.archived = false,
  });

  String get displayTitle => title.isEmpty ? 'Без названия' : title;

  factory Conversation.fromJson(Map<String, dynamic> json) {
    return Conversation(
      id: json['id'] as String,
      userId: json['user_id'] as String? ?? '',
      title: json['title'] as String? ?? '',
      channel: json['channel'] as String? ?? '',
      createdAt: _epochToDateTime(json['created_at']),
      updatedAt: _epochToDateTime(json['updated_at']),
      archived: json['archived'] as bool? ?? false,
    );
  }

  static DateTime _epochToDateTime(dynamic value) {
    if (value is num) {
      return DateTime.fromMillisecondsSinceEpoch(
        (value * 1000).round(),
        isUtc: false,
      );
    }
    return DateTime.now();
  }

  @override
  List<Object?> get props =>
      [id, userId, title, channel, createdAt, updatedAt, archived];
}
