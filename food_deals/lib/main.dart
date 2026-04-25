import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/screens/profile_setup_screen.dart';
import 'package:food_deals/services/api_service.dart';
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

  const supabaseUrl = String.fromEnvironment(
    'SUPABASE_URL',
    defaultValue: 'https://tyaqdgclmkiucqhgwcez.supabase.co',
  );
  const supabaseAnonKey = String.fromEnvironment(
    'SUPABASE_ANON_KEY',
    defaultValue:
        'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InR5YXFkZ2NsbWtpdWNxaGd3Y2V6Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzU5Njg2OTQsImV4cCI6MjA5MTU0NDY5NH0.PiuVOp7NBjT7wcnbOo1RW-np3hZ6wWwKvPcQHd07iZ8',
  );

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

/// Resolves the initial screen based on session + profile state.
///
/// Priority:
///   1. No session              → OnboardingScreen
///   2. Session + profile       → HomeScreen
///   3. Session + no profile    → ProfileSetupScreen (e.g. pre-migration users)
Future<Widget> _resolveInitialScreen() async {
  try {
    final session = Supabase.instance.client.auth.currentSession;
    if (session == null) {
      debugPrint('[${_ts()}] [LaunchRouting] no session → OnboardingScreen');
      return const OnboardingScreen();
    }

    debugPrint(
      '[${_ts()}] [LaunchRouting] session found user=${session.user.id}, '
      'checking profile…',
    );

    final apiService = ApiService();
    final profile = await apiService
        .getMyProfile(accessToken: session.accessToken)
        .timeout(const Duration(seconds: 5));

    if (profile != null) {
      debugPrint(
        '[${_ts()}] [LaunchRouting] profile found username=${profile.username} → HomeScreen',
      );
      return HomeScreen(accessToken: session.accessToken);
    }

    // Session exists but no profile yet — send to onboarding setup
    debugPrint('[${_ts()}] [LaunchRouting] no profile → ProfileSetupScreen');
    return ProfileSetupScreen(
      accessToken: session.accessToken,
      apiService: apiService,
    );
  } catch (e) {
    // Supabase may not be initialized (missing env vars) or network failure.
    // Fall back to onboarding rather than crashing.
    debugPrint('[${_ts()}] [LaunchRouting] error resolving screen: $e');
    return const OnboardingScreen();
  }
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      home: FutureBuilder<Widget>(
        future: _resolveInitialScreen(),
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            // Splash while we check session + profile
            return const Scaffold(
              backgroundColor: Colors.white,
              body: Center(child: CircularProgressIndicator(strokeWidth: 2)),
            );
          }
          return snapshot.data ?? const OnboardingScreen();
        },
      ),
    );
  }
}
