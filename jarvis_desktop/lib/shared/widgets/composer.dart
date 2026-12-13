import 'package:material_ui/material_ui.dart';
import 'package:jarvise/app/theme/app_theme.dart';

class Composer extends StatefulWidget {
  final ValueChanged<String> onSend;
  final VoidCallback? onAttach;
  final VoidCallback? onVoice;

  const Composer({
    super.key,
    required this.onSend,
    this.onAttach,
    this.onVoice,
  });

  @override
  State<Composer> createState() => _ComposerState();
}

class _ComposerState extends State<Composer> {
  final TextEditingController _controller = TextEditingController();
  bool _hasText = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _onChanged() {
    setState(() {
      _hasText = _controller.text.isNotEmpty;
    });
  }

  void _send() {
    if (_hasText) {
      widget.onSend(_controller.text);
      _controller.clear();
      setState(() => _hasText = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      color: AppTheme.background,
      padding: const EdgeInsets.all(12),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            decoration: BoxDecoration(
              color: AppTheme.surfaceElevated,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: AppTheme.divider),
            ),
            child: Row(
              children: [
                if (widget.onAttach != null)
                  IconButton(
                    icon: const Icon(Icons.attach_file, size: 20),
                    color: AppTheme.textMuted,
                    onPressed: widget.onAttach,
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                  ),
                if (widget.onVoice != null)
                  IconButton(
                    icon: const Icon(Icons.mic, size: 20),
                    color: AppTheme.textMuted,
                    onPressed: widget.onVoice,
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                  ),
                Expanded(
                  child: TextField(
                    controller: _controller,
                    onChanged: (_) => _onChanged(),
                    minLines: 1,
                    maxLines: 5,
                    style: const TextStyle(
                      fontSize: 14,
                      color: AppTheme.textPrimary,
                    ),
                    decoration: InputDecoration(
                      hintText: 'Напишите сообщение...',
                      hintStyle: TextStyle(
                        fontSize: 14,
                        color: AppTheme.textMuted,
                      ),
                      border: InputBorder.none,
                      contentPadding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 10,
                      ),
                    ),
                  ),
                ),
                if (_hasText)
                  IconButton(
                    icon: const Icon(Icons.send, size: 20),
                    color: AppTheme.accent,
                    onPressed: _send,
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                  )
                else
                  IconButton(
                    icon: const Icon(Icons.mic_none, size: 20),
                    color: AppTheme.textMuted,
                    onPressed: _send,
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}