import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:material_ui/material_ui.dart';

import 'design_tokens.dart';

/// JARVIS Desktop design tokens — monochrome "command center" palette.
/// See docs/design/JARVIS_DESKTOP_DESIGN_SYSTEM_V1.md.
class AppTheme {
  // --- Surfaces ---
  static const Color background = Color(0xFF111111);
  static const Color backgroundSecondary = Color(0xFF171717);
  static const Color surface = Color(0xFF1D1D1D);
  static const Color surfaceSecondary = Color(0xFF252525);
  static const Color surfaceElevated = surfaceSecondary;

  // --- Borders ---
  static const Color border = Color(0xFF383838);
  static const Color borderSecondary = Color(0xFF303030);
  static const Color divider = borderSecondary;

  // --- Text ---
  static const Color textPrimary = Color(0xFFF2F2F2);
  static const Color textSecondary = Color(0xFFA0A0A0);
  static const Color textMuted = Color(0xFF707070);

  // --- Accent (restrained monochrome) ---
  static const Color accent = Color(0xFFE5E5E5);
  static const Color accentHover = Color(0xFFCFCFCF);
  static const Color onAccent = Color(0xFF111111);

  // --- Semantic (muted, used sparingly) ---
  static const Color success = Color(0xFF7BA05B);
  static const Color warning = Color(0xFFC9A227);
  static const Color error = Color(0xFFC96A6A);

  static const Color card = surface;
  static const Color primary = accent;

  static ThemeData get dark => ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        scaffoldBackgroundColor: background,
        cardColor: surface,
        dividerColor: divider,

        colorScheme: const ColorScheme.dark(
          surface: surface,
          surfaceContainerHighest: surfaceSecondary,
          primary: accent,
          onPrimary: onAccent,
          secondary: surfaceSecondary,
          onSecondary: textPrimary,
          error: error,
          onError: Colors.white,
          outline: border,
          surfaceTint: Colors.transparent,
        ),

        textTheme: const TextTheme(
          displayLarge: TextStyle(
            fontSize: 32,
            fontWeight: FontWeight.w600,
            color: textPrimary,
            letterSpacing: -0.5,
          ),
          displayMedium: TextStyle(
            fontSize: 28,
            fontWeight: FontWeight.w600,
            color: textPrimary,
            letterSpacing: -0.5,
          ),
          headlineLarge: TextStyle(
            fontSize: 24,
            fontWeight: FontWeight.w600,
            color: textPrimary,
          ),
          headlineMedium: TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.w600,
            color: textPrimary,
          ),
          titleLarge: TextStyle(
            fontSize: 18,
            fontWeight: FontWeight.w600,
            color: textPrimary,
          ),
          titleMedium: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w500,
            color: textPrimary,
          ),
          bodyLarge: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w400,
            color: textPrimary,
            height: 1.5,
          ),
          bodyMedium: TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w400,
            color: textSecondary,
            height: 1.5,
          ),
          labelLarge: TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w500,
            color: textPrimary,
          ),
          bodySmall: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w400,
            color: textMuted,
          ),
          labelSmall: TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.w500,
            color: textMuted,
          ),
        ),

        elevatedButtonTheme: ElevatedButtonThemeData(
          style: ElevatedButton.styleFrom(
            backgroundColor: accent,
            foregroundColor: onAccent,
            elevation: 0,
            shadowColor: Colors.transparent,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(JarvisRadius.md),
            ),
            textStyle: const TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),

        outlinedButtonTheme: OutlinedButtonThemeData(
          style: OutlinedButton.styleFrom(
            foregroundColor: textPrimary,
            side: const BorderSide(color: border, width: 1),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(JarvisRadius.md),
            ),
          ),
        ),

        textButtonTheme: TextButtonThemeData(
          style: TextButton.styleFrom(
            foregroundColor: textPrimary,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(JarvisRadius.sm),
            ),
          ),
        ),

        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: surfaceSecondary,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(JarvisRadius.md),
            borderSide: const BorderSide(color: border),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(JarvisRadius.md),
            borderSide: const BorderSide(color: border),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(JarvisRadius.md),
            borderSide: const BorderSide(color: textSecondary, width: 1),
          ),
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 12,
            vertical: 10,
          ),
          hintStyle: const TextStyle(color: textMuted, fontSize: 14),
        ),

        dividerTheme: const DividerThemeData(
          color: divider,
          space: 1,
          thickness: 1,
        ),

        listTileTheme: const ListTileThemeData(
          contentPadding: EdgeInsets.symmetric(horizontal: 16, vertical: 4),
          titleTextStyle: TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w500,
            color: textPrimary,
          ),
          subtitleTextStyle: TextStyle(
            fontSize: 12,
            color: textSecondary,
          ),
          iconColor: textMuted,
          selectedColor: textPrimary,
          dense: true,
        ),

        switchTheme: SwitchThemeData(
          thumbColor: WidgetStateProperty.resolveWith<Color>((states) {
            return states.contains(WidgetState.selected)
                ? textPrimary
                : textMuted;
          }),
          trackColor: WidgetStateProperty.resolveWith<Color>((states) {
            return states.contains(WidgetState.selected)
                ? surfaceElevated
                : backgroundSecondary;
          }),
        ),

        chipTheme: ChipThemeData(
          backgroundColor: surface,
          selectedColor: surfaceSecondary,
          secondarySelectedColor: surfaceSecondary,
          labelStyle: const TextStyle(
            fontSize: 12,
            color: textPrimary,
          ),
          secondaryLabelStyle: const TextStyle(
            fontSize: 12,
            color: textPrimary,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(JarvisRadius.sm),
            side: const BorderSide(color: border),
          ),
        ),

        scrollbarTheme: ScrollbarThemeData(
          thumbColor: WidgetStateProperty.all(border),
          thickness: WidgetStateProperty.all(6),
          radius: const Radius.circular(4),
        ),

        pageTransitionsTheme: const PageTransitionsTheme(
          builders: {
            TargetPlatform.macOS: ZoomPageTransitionsBuilder(),
            TargetPlatform.windows: ZoomPageTransitionsBuilder(),
            TargetPlatform.linux: ZoomPageTransitionsBuilder(),
            TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
            TargetPlatform.android: ZoomPageTransitionsBuilder(),
          },
        ),
      );
}
