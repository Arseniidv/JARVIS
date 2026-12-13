/// Base exception for all JARVIS app errors.
 class AppException implements Exception {
  final String message;
  final String? code;
  final bool isRetryable;

  AppException({
    required this.message,
    this.code,
    this.isRetryable = false,
  });

  @override
  String toString() => 'AppException$code: $message';
}

/// Network-related errors (API, WebSocket).
class NetworkException extends AppException {
  NetworkException({
    required super.message,
    super.code,
    super.isRetryable = true,
  });
}

/// Authentication / session errors.
class AuthException extends AppException {
  AuthException({
    required super.message,
    super.code,
  });
}

/// Validation errors.
class ValidationException extends AppException {
  ValidationException({
    required super.message,
    super.code,
  });
}

/// Storage errors.
class StorageException extends AppException {
  StorageException({
    required super.message,
    super.code,
  });
}