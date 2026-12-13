import 'package:shared_preferences/shared_preferences.dart';

/// Session storage backed by SharedPreferences.
///
/// flutter_secure_storage (Keychain) requires a provisioning profile with
/// keychain-access-groups on macOS; unsigned debug builds get
/// errSecMissingEntitlement (-34018). The session token is a localhost
/// bearer credential, so prefs-level storage is acceptable for now —
/// revisit when the app gets a development signature.
class SecureStorage {
  static const _tokenKey = 'jarvis_auth_token';
  static const _userIdKey = 'jarvis_user_id';

  final SharedPreferences _prefs;

  SecureStorage(this._prefs);

  Future<void> saveToken(String token) async {
    await _prefs.setString(_tokenKey, token);
  }

  Future<String?> getToken() async => _prefs.getString(_tokenKey);

  Future<void> deleteToken() async {
    await _prefs.remove(_tokenKey);
  }

  Future<void> saveUserId(String userId) async {
    await _prefs.setString(_userIdKey, userId);
  }

  Future<String?> getUserId() async => _prefs.getString(_userIdKey);

  Future<void> clear() async {
    await _prefs.remove(_tokenKey);
    await _prefs.remove(_userIdKey);
  }
}
