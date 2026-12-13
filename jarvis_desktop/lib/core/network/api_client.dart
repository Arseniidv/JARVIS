import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:jarvise/core/auth/auth_service.dart';
import 'package:jarvise/core/errors/app_exception.dart';

class ApiClient {
  static const _timeout = Duration(seconds: 30);

  final http.Client _httpClient;
  final AuthService _authService;
  final String baseUrl;

  ApiClient({
    required this._httpClient,
    required this._authService,
    required this.baseUrl,
  });

  Future<Map<String, dynamic>> get(String path, {Map<String, String>? query}) async {
    final uri = Uri.parse('$baseUrl$path').replace(queryParameters: query);
    final response = await _httpClient
        .get(uri, headers: {..._authHeaders, 'Content-Type': 'application/json'})
        .timeout(_timeout);
    return _handleResponse(response);
  }

  Future<Map<String, dynamic>> post(String path,
      {Map<String, dynamic>? body, Map<String, String>? query}) async {
    final uri = Uri.parse('$baseUrl$path').replace(queryParameters: query);
    final response = await _httpClient
        .post(
          uri,
          headers: {..._authHeaders, 'Content-Type': 'application/json'},
          body: body != null ? jsonEncode(body) : null,
        )
        .timeout(_timeout);
    return _handleResponse(response);
  }

  Future<Map<String, dynamic>> patch(String path,
      {Map<String, dynamic>? body}) async {
    final uri = Uri.parse('$baseUrl$path');
    final response = await _httpClient
        .patch(
          uri,
          headers: {..._authHeaders, 'Content-Type': 'application/json'},
          body: body != null ? jsonEncode(body) : null,
        )
        .timeout(_timeout);
    return _handleResponse(response);
  }

  Future<Map<String, dynamic>> delete(String path) async {
    final uri = Uri.parse('$baseUrl$path');
    final response = await _httpClient
        .delete(uri, headers: {..._authHeaders, 'Content-Type': 'application/json'})
        .timeout(_timeout);
    return _handleResponse(response);
  }

  Map<String, String> get _authHeaders => _authService.authHeaders;

  Map<String, dynamic> _handleResponse(http.Response response) {
    if (response.statusCode >= 200 && response.statusCode < 300) {
      if (response.body.isEmpty) return {};
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw AuthException(message: 'Unauthorized', code: '401');
    }

    if (response.statusCode == 403) {
      throw AuthException(message: 'Forbidden', code: '403');
    }

    if (response.statusCode == 404) {
      throw AppException(message: 'Not found', code: '404');
    }

    if (response.statusCode >= 500) {
      throw NetworkException(
        message: 'Server error (${response.statusCode})',
        code: '${response.statusCode}',
        isRetryable: true,
      );
    }

    throw AppException(
      message: 'Request failed (${response.statusCode})',
      code: '${response.statusCode}',
    );
  }
}