import 'package:flutter/material.dart';

import 'theme/tokens.dart';

/// Legacy style constants, kept so screens keep compiling while they migrate to
/// [AppColors] / [AppText] one screen at a time.
///
/// These now forward to the design tokens rather than holding their own values,
/// so a screen picks up the redesign's palette before it gets rewritten.
///
/// Prefer [AppColors] and [AppText] in new code. These get `@Deprecated` once
/// the last screen stops using them — doing it now would bury real analyzer
/// output under hundreds of usage warnings.
const primary = AppColors.coral;
const textfieldColor = AppColors.peach;
const white = Colors.white;
const black = Colors.black;

// No `fontFamily` here on purpose: these merge with the theme's default text
// style, so they inherit DM Sans without every screen naming it. `fontWeight`
// drives the variable font's weight axis directly (see test/theme_test.dart).
// Sizes stay as they were, to avoid reflowing screens that have not been
// redesigned yet.
const h1 = TextStyle(fontSize: 33, fontWeight: FontWeight.w500, color: primary);
const h2 = TextStyle(fontSize: 30, fontWeight: FontWeight.bold, color: primary);
const body = TextStyle(fontSize: 14, fontWeight: FontWeight.normal);
