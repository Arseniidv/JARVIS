import 'package:equatable/equatable.dart';

/// A realtime event delivered over /api/ws. Envelope mirrors the backend
/// EventBus: {id, type, ts, user_id, data}.
class JarvisEvent extends Equatable {
  final String id;
  final String type;
  final double ts;
  final String userId;
  final Map<String, dynamic> data;

  const JarvisEvent({
    required this.id,
    required this.type,
    required this.ts,
    required this.userId,
    this.data = const {},
  });

  factory JarvisEvent.fromJson(Map<String, dynamic> json) {
    return JarvisEvent(
      id: json['id'] as String? ?? '',
      type: json['type'] as String? ?? '',
      ts: (json['ts'] as num?)?.toDouble() ?? 0,
      userId: json['user_id'] as String? ?? '',
      data: (json['data'] as Map<String, dynamic>?) ?? const {},
    );
  }

  String? get conversationId => data['conversation_id'] as String?;

  @override
  List<Object?> get props => [id, type, ts, userId, data];
}
