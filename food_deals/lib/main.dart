import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

String _ts() => DateTime.now().toIso8601String();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  FlutterError.onError = (details) {
    debugPrint('[${_ts()}] [FlutterError] ${details.exceptionAsString()}');
    debugPrintStack(stackTrace: details.stack);
  };

  PlatformDispatcher.instance.onError = (error, stack) {
    debugPrint('[${_ts()}] [PlatformError] $error');
    debugPrintStack(stackTrace: stack);
    return false;
  };

  const supabaseUrl = String.fromEnvironment('SUPABASE_URL');
  const supabaseAnonKey = String.fromEnvironment('SUPABASE_ANON_KEY');

  if (supabaseUrl.isNotEmpty && supabaseAnonKey.isNotEmpty) {
    try {
      await Supabase.initialize(
        url: supabaseUrl,
        anonKey: supabaseAnonKey,
      ).timeout(const Duration(seconds: 8));
      debugPrint('[${_ts()}] [Supabase] initialize completed');

      Supabase.instance.client.auth.onAuthStateChange.listen((authState) {
        final session = authState.session;
        debugPrint(
          '[${_ts()}] [SupabaseAuthEvent] event=${authState.event.name} '
          'session=${session != null} user=${session?.user.id}',
        );
      });
    } catch (e) {
      debugPrint('Supabase init skipped at startup: $e');
    }
  } else {
    debugPrint(
      'Supabase not initialized: missing SUPABASE_URL or SUPABASE_ANON_KEY. '
      'Email/password flows still work; Google OAuth requires these values.',
    );
  }

  runApp(const MyApp());
}

Widget _resolveInitialScreen() {
  try {
    final session = Supabase.instance.client.auth.currentSession;
    if (session != null) {
      debugPrint(
        '[${_ts()}] [LaunchRouting] session found, routing to HomeScreen user=${session.user.id}',
      );
      return HomeScreen(accessToken: session.accessToken);
    }
  } catch (_) {
    // Supabase may not be initialized when env vars are absent.
  }

  debugPrint(
    '[${_ts()}] [LaunchRouting] no session, routing to OnboardingScreen',
  );
  return const OnboardingScreen();
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(home: _resolveInitialScreen());
  }
}
