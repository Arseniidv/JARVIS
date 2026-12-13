import 'package:material_ui/material_ui.dart';

import '../../app/theme/app_theme.dart';
import '../../app/theme/design_tokens.dart';
import 'page_frame.dart';

/// Bordered surface used for panels and cards across the workspace.
class JarvisPanel extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? color;

  const JarvisPanel({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(JarvisSpace.lg),
    this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: color ?? AppTheme.surface,
        borderRadius: BorderRadius.circular(JarvisRadius.lg),
        border: Border.all(color: AppTheme.borderSecondary),
      ),
      padding: padding,
      child: child,
    );
  }
}

/// Small uppercase-style section label.
class JarvisSectionLabel extends StatelessWidget {
  final String text;

  const JarvisSectionLabel(this.text, {super.key});

  @override
  Widget build(BuildContext context) {
    return Text(
      text.toUpperCase(),
      style: const TextStyle(
        fontSize: 11,
        fontWeight: FontWeight.w600,
        letterSpacing: 0.8,
        color: AppTheme.textMuted,
      ),
    );
  }
}

/// Sidebar navigation entry.
class JarvisNavItem extends StatelessWidget {
  final IconData icon;
  final String label;
  final bool selected;
  final VoidCallback? onTap;
  final bool planned;

  const JarvisNavItem({
    super.key,
    required this.icon,
    required this.label,
    this.selected = false,
    this.onTap,
    this.planned = false,
  });

  @override
  Widget build(BuildContext context) {
    final fg = selected ? AppTheme.textPrimary : AppTheme.textSecondary;
    return MouseRegion(
      cursor: SystemMouseCursors.click,
      child: GestureDetector(
        onTap: onTap,
        child: Container(
          height: 34,
          margin: const EdgeInsets.symmetric(horizontal: JarvisSpace.sm),
          padding: const EdgeInsets.symmetric(horizontal: JarvisSpace.md),
          decoration: BoxDecoration(
            color: selected ? AppTheme.surfaceSecondary : Colors.transparent,
            borderRadius: BorderRadius.circular(JarvisRadius.md),
            border: selected
                ? Border.all(color: AppTheme.border)
                : null,
          ),
          child: Row(
            children: [
              Icon(icon, size: JarvisIconSize.sm, color: fg),
              const SizedBox(width: JarvisSpace.md),
              Expanded(
                child: Text(
                  label,
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight:
                        selected ? FontWeight.w500 : FontWeight.w400,
                    color: fg,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              if (planned)
                const Text(
                  'soon',
                  style: TextStyle(fontSize: 10, color: AppTheme.textMuted),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Colored status dot with optional label.
class JarvisStatusDot extends StatelessWidget {
  final Color color;
  final String? label;

  const JarvisStatusDot({super.key, required this.color, this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 8,
          height: 8,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        if (label != null) ...[
          const SizedBox(width: JarvisSpace.sm),
          Text(
            label!,
            style: const TextStyle(fontSize: 11, color: AppTheme.textMuted),
          ),
        ],
      ],
    );
  }
}

/// Compact key/value row used on Overview and context panels.
class JarvisKeyValue extends StatelessWidget {
  final String label;
  final String value;
  final Color? valueColor;

  const JarvisKeyValue({
    super.key,
    required this.label,
    required this.value,
    this.valueColor,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: JarvisSpace.xs),
      child: Row(
        children: [
          Expanded(
            child: Text(
              label,
              style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
            ),
          ),
          Flexible(
            child: Text(
              value,
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w500,
                color: valueColor ?? AppTheme.textPrimary,
              ),
              textAlign: TextAlign.right,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }
}

/// Honest empty state — never fake content.
class JarvisEmptyState extends StatelessWidget {
  final IconData icon;
  final String title;
  final String? subtitle;
  final Widget? action;

  const JarvisEmptyState({
    super.key,
    required this.icon,
    required this.title,
    this.subtitle,
    this.action,
  });

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(JarvisSpace.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 40, color: AppTheme.textMuted),
            const SizedBox(height: JarvisSpace.md),
            Text(
              title,
              style: const TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w500,
                color: AppTheme.textSecondary,
              ),
              textAlign: TextAlign.center,
            ),
            if (subtitle != null) ...[
              const SizedBox(height: JarvisSpace.xs),
              Text(
                subtitle!,
                style: const TextStyle(
                  fontSize: 12,
                  color: AppTheme.textMuted,
                ),
                textAlign: TextAlign.center,
              ),
            ],
            if (action != null) ...[
              const SizedBox(height: JarvisSpace.lg),
              action!,
            ],
          ],
        ),
      ),
    );
  }
}

/// Honest placeholder for modules whose backend is not implemented yet.
class JarvisPlannedPage extends StatelessWidget {
  final String title;
  final String subtitle;
  final IconData icon;
  final String description;

  const JarvisPlannedPage({
    super.key,
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.description,
  });

  @override
  Widget build(BuildContext context) {
    return JarvisPageFrame(
      title: title,
      subtitle: subtitle,
      child: JarvisEmptyState(
        icon: icon,
        title: 'Раздел в разработке',
        subtitle: description,
      ),
    );
  }
}

class JarvisLoadingView extends StatelessWidget {
  final String? label;

  const JarvisLoadingView({super.key, this.label});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const SizedBox(
            width: 20,
            height: 20,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
          if (label != null) ...[
            const SizedBox(height: JarvisSpace.md),
            Text(
              label!,
              style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
            ),
          ],
        ],
      ),
    );
  }
}

class JarvisErrorView extends StatelessWidget {
  final Object error;
  final VoidCallback? onRetry;

  const JarvisErrorView({super.key, required this.error, this.onRetry});

  @override
  Widget build(BuildContext context) {
    return JarvisEmptyState(
      icon: Icons.error_outline,
      title: 'Не удалось загрузить данные',
      subtitle: '$error',
      action: onRetry == null
          ? null
          : OutlinedButton(
              onPressed: onRetry,
              child: const Text('Повторить'),
            ),
    );
  }
}
