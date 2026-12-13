import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_theme.dart';
import '../../core/providers.dart';

/// Device pairing screen: the backend sends a confirm request to the
/// owner's Telegram; the app polls until the owner taps the button, then
/// exchanges the confirmed pairing for a session automatically.
class LoginPage extends ConsumerStatefulWidget {
  const LoginPage({super.key});

  @override
  ConsumerState<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends ConsumerState<LoginPage> {
  final _serverController = TextEditingController();
  bool _waiting = false;
  bool _busy = false;
  String? _error;
  String? _pairingId;
  Timer? _pollTimer;

  @override
  void initState() {
    super.initState();
    _serverController.text = ref.read(serverUrlProvider);
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _serverController.dispose();
    super.dispose();
  }

  Future<void> _startPairing() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(serverUrlProvider.notifier).set(
            _serverController.text,
          );
      final pairingId =
          await ref.read(authControllerProvider.notifier).startTelegramPairing();
      if (!mounted) return;
      setState(() {
        _waiting = true;
        _pairingId = pairingId;
      });
      _pollTimer = Timer.periodic(
        const Duration(seconds: 2),
        (_) => _pollStatus(),
      );
    } catch (e) {
      if (mounted) {
        setState(() => _error = 'Не удалось связаться с сервером: $e');
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pollStatus() async {
    final id = _pairingId;
    if (id == null || id.isEmpty) return;
    String status;
    try {
      status = await ref
          .read(authControllerProvider.notifier)
          .devicePairingStatus(id);
    } catch (_) {
      // Transient poll errors are ignored; the next tick retries.
      return;
    }
    if (!mounted) return;
    if (status == 'confirmed') {
      _pollTimer?.cancel();
      try {
        await ref
            .read(authControllerProvider.notifier)
            .completeTelegramPairing(id);
      } catch (e) {
        if (mounted) {
          setState(() {
            _waiting = false;
            _pairingId = null;
            _error = 'Сессия не создана: $e';
          });
        }
      }
    } else if (status == 'denied') {
      _pollTimer?.cancel();
      setState(() {
        _waiting = false;
        _pairingId = null;
        _error = 'Подключение отклонено в Telegram';
      });
    } else if (status == 'expired' || status == 'unknown') {
      _pollTimer?.cancel();
      setState(() {
        _waiting = false;
        _pairingId = null;
        _error = 'Запрос устарел — попробуйте ещё раз';
      });
    }
  }

  void _cancelWaiting() {
    _pollTimer?.cancel();
    setState(() {
      _waiting = false;
      _pairingId = null;
      _error = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: SizedBox(
          width: 420,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Icon(
                Icons.hub_outlined,
                size: 56,
                color: AppTheme.accent,
              ),
              const SizedBox(height: 16),
              const Text(
                'JARVIS',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 28,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 4,
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Персональный ИИ-ассистент',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 14, color: AppTheme.textSecondary),
              ),
              const SizedBox(height: 40),
              TextField(
                controller: _serverController,
                enabled: !_busy && !_waiting,
                decoration: const InputDecoration(
                  labelText: 'Адрес сервера',
                  hintText: 'http://localhost:8000',
                  prefixIcon: Icon(Icons.dns_outlined, size: 20),
                ),
              ),
              const SizedBox(height: 16),
              if (!_waiting)
                ElevatedButton(
                  onPressed: _busy ? null : _startPairing,
                  child: _busy
                      ? const SizedBox(
                          height: 18,
                          width: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Text('Подключить через Telegram'),
                )
              else ...[
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppTheme.accent.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppTheme.divider),
                  ),
                  child: const Column(
                    children: [
                      SizedBox(
                        height: 20,
                        width: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      ),
                      SizedBox(height: 12),
                      Text(
                        'Запрос отправлен в Telegram.\n'
                        'Нажмите «Подключить» в сообщении от бота — '
                        'приложение войдёт автоматически.',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 13,
                          color: AppTheme.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                TextButton(
                  onPressed: _cancelWaiting,
                  child: const Text('Отмена'),
                ),
              ],
              if (_error != null) ...[
                const SizedBox(height: 16),
                Text(
                  _error!,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    fontSize: 13,
                    color: AppTheme.error,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
