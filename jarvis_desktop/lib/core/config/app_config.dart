/// Static app configuration. The API base URL can be overridden at build
/// time: `flutter run --dart-define=JARVIS_API_URL=http://host:8000`.
class AppConfig {
  static const String apiBaseUrl = String.fromEnvironment(
    'JARVIS_API_URL',
    defaultValue: 'http://localhost:8000',
  );

  static const String appName = 'JARVIS';
}
