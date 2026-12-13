import 'package:jarvise/core/storage/secure_storage.dart';

class AuthService {
  final SecureStorage _storage;

  String? _token;
  String? _userId;

  AuthService(this._storage);

  String? get token => _token;
  String? get userId => _userId;
  bool get isAuthenticated => _token != null && _userId != null;

  Future<void> initialize() async {
    _token = await _storage.getToken();
    _userId = await _storage.getUserId();
  }

  Future<void> setSession({required String token, required String userId}) async {
    _token = token;
    _userId = userId;
    await _storage.saveToken(token);
    await _storage.saveUserId(userId);
  }

  Future<void> logout() async {
    _token = null;
    _userId = null;
    await _storage.clear();
  }

  Map<String, String> get authHeaders => {
        if (isAuthenticated) 'Authorization': 'Bearer $_token',
      };
}