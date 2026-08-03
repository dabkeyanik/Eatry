import 'dart:ui';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:food_deals/routing.dart';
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

/// Widest the app content is allowed to get on a desktop browser.
///
/// The layouts are phone-first, so letting them span a monitor stretches every
/// row into unreadable full-width bands. This keeps a phone-shaped column.
const double _maxContentWidth = 520;

/// Centres the app in a fixed-width column on wide screens.
///
/// The overridden [MediaQuery] matters as much as the [SizedBox]: screens size
/// themselves off `MediaQuery.size.width`, so without it they would lay out for
/// the full window while being painted into a 520px column, and overflow.
Widget _webShell(BuildContext context, Widget? child) {
  if (child == null) {
    return const SizedBox.shrink();
  }
  if (!kIsWeb) {
    return child;
  }

  final media = MediaQuery.of(context);
  if (media.size.width <= _maxContentWidth) {
    return child;
  }

  return ColoredBox(
    color: const Color(0xFFF2F2F2),
    child: Center(
      child: ClipRect(
        child: SizedBox(
          width: _maxContentWidth,
          child: MediaQuery(
            data: media.copyWith(
              size: Size(_maxContentWidth, media.size.height),
            ),
            child: child,
          ),
        ),
      ),
    ),
  );
}

/// Splash that resolves session + profile, then swaps in the right screen.
class _LaunchGate extends StatefulWidget {
  const _LaunchGate();

  @override
  State<_LaunchGate> createState() => _LaunchGateState();
}

class _LaunchGateState extends State<_LaunchGate> {
  // Held in state so the future is not restarted on every rebuild.
  late final Future<Widget> _initialScreen = _resolveInitialScreen();

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Widget>(
      future: _initialScreen,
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
    );
  }
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    const root = _LaunchGate();

    return MaterialApp(
      title: 'Eatry',
      builder: _webShell,
      // No `initialRoute`: Flutter web defaults it to the browser's current
      // path, which is what makes `/deals/<id>` links resolve on a cold load.
      onGenerateInitialRoutes: (initialRoute) =>
          buildInitialRoutes(initialRoute, root),
      onGenerateRoute: (settings) => generateRoute(settings, root),
    );
  }
}
