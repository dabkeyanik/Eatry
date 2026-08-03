import 'package:flutter/material.dart';

import 'tokens.dart';

/// Material 3 theme built from [AppColors] / [AppText].
///
/// Light only — the redesign does not specify a dark palette. The tokens are
/// structured so a dark scheme can be added here later without touching screens.
ThemeData buildAppTheme() {
  const scheme = ColorScheme.light(
    primary: AppColors.coral,
    onPrimary: Colors.white,
    secondary: AppColors.peach,
    onSecondary: AppColors.ink,
    surface: AppColors.surface,
    onSurface: AppColors.ink,
    error: AppColors.destructive,
    onError: Colors.white,
    outline: AppColors.hairline,
  );

  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: AppColors.lilac,
    fontFamily: AppText.sans,

    textTheme: TextTheme(
      displayMedium: AppText.display,
      headlineMedium: AppText.heading,
      titleLarge: AppText.subhead,
      titleMedium: AppText.bodyStrong,
      bodyMedium: AppText.body,
      bodySmall: AppText.caption,
      labelSmall: AppText.micro,
    ),

    appBarTheme: const AppBarTheme(
      backgroundColor: AppColors.surface,
      foregroundColor: AppColors.ink,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
    ),

    cardTheme: CardThemeData(
      color: AppColors.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: const RoundedRectangleBorder(borderRadius: AppRadius.cardBorder),
    ),

    // Buttons are fully rounded throughout the design.
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: AppColors.coral,
        foregroundColor: Colors.white,
        elevation: 0,
        minimumSize: const Size.fromHeight(52),
        shape: const RoundedRectangleBorder(borderRadius: AppRadius.pill),
        textStyle: AppText.bodyStrong,
      ),
    ),

    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: AppColors.coral,
        textStyle: AppText.bodyStrong,
      ),
    ),

    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: AppColors.ink,
        minimumSize: const Size.fromHeight(48),
        side: const BorderSide(color: AppColors.hairline),
        shape: const RoundedRectangleBorder(borderRadius: AppRadius.pill),
        textStyle: AppText.bodyStrong,
      ),
    ),

    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.peach,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      hintStyle: AppText.body.copyWith(color: AppColors.inkFaint),
      border: const OutlineInputBorder(
        borderRadius: AppRadius.blockBorder,
        borderSide: BorderSide.none,
      ),
      enabledBorder: const OutlineInputBorder(
        borderRadius: AppRadius.blockBorder,
        borderSide: BorderSide.none,
      ),
      focusedBorder: const OutlineInputBorder(
        borderRadius: AppRadius.blockBorder,
        borderSide: BorderSide(color: AppColors.coral, width: 1.6),
      ),
      errorBorder: const OutlineInputBorder(
        borderRadius: AppRadius.blockBorder,
        borderSide: BorderSide(color: AppColors.destructive, width: 1.4),
      ),
    ),

    chipTheme: ChipThemeData(
      backgroundColor: AppColors.chip,
      selectedColor: AppColors.coral,
      labelStyle: AppText.caption,
      side: BorderSide.none,
      shape: const RoundedRectangleBorder(borderRadius: AppRadius.pill),
    ),

    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: AppColors.surface,
      indicatorColor: AppColors.peach,
      elevation: 0,
      labelTextStyle: WidgetStatePropertyAll(AppText.micro),
    ),

    bottomSheetTheme: const BottomSheetThemeData(
      backgroundColor: AppColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
      ),
    ),

    dividerTheme: const DividerThemeData(
      color: AppColors.hairline,
      thickness: 1,
      space: 1,
    ),

    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: AppColors.ink,
      contentTextStyle: AppText.body.copyWith(color: Colors.white),
      shape: const RoundedRectangleBorder(borderRadius: AppRadius.blockBorder),
    ),
  );
}
