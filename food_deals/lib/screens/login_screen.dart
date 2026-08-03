import 'package:flutter/material.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/auth_form.dart';
import 'package:food_deals/widgets/controls.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({
    super.key,
    this.apiService,
    this.enableLocationLookup = true,
    this.enableMap = true,
  });

  final ApiService? apiService;
  final bool enableLocationLookup;
  final bool enableMap;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  late final ApiService _apiService = widget.apiService ?? ApiService();

  bool _isLoading = false;

  String _ts() => DateTime.now().toIso8601String();

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    final email = _emailController.text.trim();
    final password = _passwordController.text;

    if (email.isEmpty || password.isEmpty) {
      _showMessage('Please enter email and password.');
      return;
    }

    setState(() {
      _isLoading = true;
    });

    try {
      final token = await _apiService.login(email: email, password: password);

      if (!mounted) {
        return;
      }

      Navigator.pushReplacement(
        context,
        MaterialPageRoute(
          builder: (context) => HomeScreen(
            accessToken: token,
            apiService: _apiService,
            enableLocationLookup: widget.enableLocationLookup,
            enableMap: widget.enableMap,
          ),
        ),
      );
    } catch (e) {
      _showMessage(e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _loginWithGoogle() async {
    debugPrint('[${_ts()}] [LoginScreen] Google button tapped');
    setState(() {
      _isLoading = true;
    });

    try {
      final token = await _apiService.signInWithGoogle();
      debugPrint(
        '[${_ts()}] [LoginScreen] Google token received length=${token.length}',
      );

      if (!mounted) {
        debugPrint(
          '[${_ts()}] [LoginScreen] Widget unmounted before navigation',
        );
        return;
      }

      debugPrint('[${_ts()}] [LoginScreen] Navigating to HomeScreen');
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(
          builder: (context) => HomeScreen(
            accessToken: token,
            apiService: _apiService,
            enableLocationLookup: widget.enableLocationLookup,
            enableMap: widget.enableMap,
          ),
        ),
      );
    } catch (e) {
      debugPrint('[${_ts()}] [LoginScreen] Google flow failed: $e');
      _showMessage(e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  void _showMessage(String message) {
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  void _openSignup() {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => SignupScreen(
          apiService: _apiService,
          enableLocationLookup: widget.enableLocationLookup,
          enableMap: widget.enableMap,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AuthScaffold(
      children: [
        const AuthHeading(
          title: 'Welcome back',
          subtitle: "Log in to see today's top deals.",
        ),
        const SizedBox(height: AppSpacing.xl),
        AppTextField(
          hint: 'Email address',
          controller: _emailController,
          icon: Icons.alternate_email,
          keyboardType: TextInputType.emailAddress,
        ),
        const SizedBox(height: AppSpacing.md),
        AppTextField(
          hint: 'Password',
          controller: _passwordController,
          icon: Icons.lock_outline,
          obscureText: true,
          onSubmitted: (_) => _isLoading ? null : _login(),
        ),
        Align(
          alignment: Alignment.centerRight,
          child: TextButton(
            onPressed: () {},
            child: Text(
              'Forgot password?',
              style: AppText.body.copyWith(
                color: AppColors.coral,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.sm),
        PillButton(
          label: 'Log In',
          loading: _isLoading,
          onPressed: _login,
        ),
        const SizedBox(height: AppSpacing.xl),
        const LabelledDivider(label: 'OR CONTINUE WITH'),
        const SizedBox(height: AppSpacing.lg),
        Row(
          children: [
            SocialButton(
              label: 'Apple',
              asset: 'assets/apple.png',
              onPressed: () {},
            ),
            const SizedBox(width: AppSpacing.md),
            SocialButton(
              label: 'Google',
              asset: 'assets/google.png',
              onPressed: _isLoading ? null : _loginWithGoogle,
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.lg),
        AuthSwitchLine(
          prompt: 'New here?',
          actionLabel: 'Create account',
          onPressed: _openSignup,
        ),
      ],
    );
  }
}
