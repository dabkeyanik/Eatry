import 'package:flutter/material.dart';
import 'package:food_deals/screens/profile_setup_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/theme/tokens.dart';
import 'package:food_deals/widgets/auth_form.dart';
import 'package:food_deals/widgets/controls.dart';

class SignupScreen extends StatefulWidget {
  const SignupScreen({
    super.key,
    this.apiService,
    this.enableLocationLookup = true,
    this.enableMap = true,
  });

  final ApiService? apiService;
  final bool enableLocationLookup;
  final bool enableMap;

  @override
  State<SignupScreen> createState() => _SignupScreenState();
}

class _SignupScreenState extends State<SignupScreen> {
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  late final ApiService _apiService = widget.apiService ?? ApiService();

  bool _isLoading = false;
  String _loadingMessage = 'Creating account...';

  String _ts() => DateTime.now().toIso8601String();

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  void _goToProfileSetup(String token) {
    if (!mounted) return;
    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (_) => ProfileSetupScreen(
          accessToken: token,
          apiService: _apiService,
          enableLocationLookup: widget.enableLocationLookup,
          enableMap: widget.enableMap,
        ),
      ),
    );
  }

  Future<void> _signup() async {
    final email = _emailController.text.trim();
    final password = _passwordController.text;

    if (email.isEmpty || password.isEmpty) {
      _showMessage('Please enter email and password.');
      return;
    }

    setState(() {
      _isLoading = true;
      _loadingMessage = 'Creating account...';
    });

    try {
      final signupToken = await _apiService.signup(
        email: email,
        password: password,
      );
      var token = signupToken;
      if (token == null || token.isEmpty) {
        if (mounted) {
          setState(() {
            _loadingMessage = 'Signing you in...';
          });
        }
        token = await _apiService.login(email: email, password: password);
      }

      if (!mounted) {
        return;
      }

      _goToProfileSetup(token);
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

  Future<void> _signupWithGoogle() async {
    debugPrint('[${_ts()}] [SignupScreen] Google button tapped');
    setState(() {
      _isLoading = true;
      _loadingMessage = 'Connecting to Google...';
    });

    try {
      final token = await _apiService.signInWithGoogle();
      debugPrint(
        '[${_ts()}] [SignupScreen] Google token received length=${token.length}',
      );

      if (!mounted) {
        debugPrint(
          '[${_ts()}] [SignupScreen] Widget unmounted before navigation',
        );
        return;
      }

      debugPrint('[${_ts()}] [SignupScreen] Navigating to ProfileSetupScreen');
      _goToProfileSetup(token);
    } catch (e) {
      debugPrint('[${_ts()}] [SignupScreen] Google flow failed: $e');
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

  @override
  Widget build(BuildContext context) {
    return AuthScaffold(
      children: [
        const AuthHeading(
          title: 'Create account',
          subtitle: 'Start finding the best deals for your goals.',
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
          onSubmitted: (_) => _isLoading ? null : _signup(),
        ),
        const SizedBox(height: AppSpacing.lg),
        PillButton(
          label: 'Create Account',
          loading: _isLoading,
          onPressed: _signup,
        ),
        // Signup can take two round trips — create, then sign in — so it says
        // which one it is on rather than spinning silently.
        AnimatedSwitcher(
          duration: const Duration(milliseconds: 180),
          child: _isLoading
              ? Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.sm),
                  child: Text(
                    _loadingMessage,
                    key: ValueKey(_loadingMessage),
                    style: AppText.caption,
                    textAlign: TextAlign.center,
                  ),
                )
              : const SizedBox.shrink(),
        ),
        const SizedBox(height: AppSpacing.xl),
        const LabelledDivider(label: 'OR'),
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
              onPressed: _isLoading ? null : _signupWithGoogle,
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.lg),
        Text(
          'By signing up you agree to our Terms of Service and Privacy Policy.',
          style: AppText.caption.copyWith(color: AppColors.inkTertiary),
          textAlign: TextAlign.center,
        ),
        const SizedBox(height: AppSpacing.sm),
        AuthSwitchLine(
          prompt: 'Already have an account?',
          actionLabel: 'Log in',
          onPressed: () => Navigator.pop(context),
        ),
      ],
    );
  }
}

