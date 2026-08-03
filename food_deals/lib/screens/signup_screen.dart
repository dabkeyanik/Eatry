import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/profile_setup_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/widgets/responsive.dart';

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
    return Scaffold(
      body: Stack(
        children: [
          Positioned(
            top: -330,
            right: -330,
            child: Container(
              height: 600,
              width: 600,
              decoration: const BoxDecoration(
                color: textfieldColor,
                shape: BoxShape.circle,
              ),
            ),
          ),
          Positioned(
            top: -((1 / 4) * 500),
            right: -((1 / 4) * 500),
            child: Container(
              height: 500,
              width: 500,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                border: Border.all(color: textfieldColor, width: 2),
              ),
            ),
          ),
          SafeArea(
            child: SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 22),
              child: FormCard(
                child: Column(
                  children: [
                    // The phone layout pads the form down the screen; inside a
                    // desktop card that whitespace is just a tall empty box.
                    SizedBox(height: isWideLayout(context) ? 28 : 100),
                    Text('Create Account', style: h2),
                    const SizedBox(height: 10),
                    Text(
                      'Sign up to start finding food deals.',
                      style: h2.copyWith(fontSize: 18, color: black),
                      textAlign: TextAlign.center,
                    ),
                    SizedBox(height: isWideLayout(context) ? 36 : 100),
                    TextField(
                      controller: _emailController,
                      keyboardType: TextInputType.emailAddress,
                      decoration: InputDecoration(
                        fillColor: textfieldColor,
                        filled: true,
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(10),
                          borderSide: BorderSide.none,
                        ),
                        hintText: 'Email',
                      ),
                    ),
                    const SizedBox(height: 20),
                    TextField(
                      controller: _passwordController,
                      obscureText: true,
                      decoration: InputDecoration(
                        fillColor: textfieldColor,
                        filled: true,
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(10),
                          borderSide: BorderSide.none,
                        ),
                        hintText: 'Password',
                      ),
                    ),
                    const SizedBox(height: 30),
                    SizedBox(
                      width: 250,
                      child: Column(
                        children: [
                          SizedBox(
                            height: 60,
                            width: double.infinity,
                            child: ElevatedButton(
                              onPressed: _isLoading ? null : _signup,
                              style: ElevatedButton.styleFrom(
                                backgroundColor: primary,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(30),
                                ),
                              ),
                              child: _isLoading
                                  ? const SizedBox(
                                      height: 20,
                                      width: 20,
                                      child: CircularProgressIndicator(
                                        color: white,
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : Text(
                                      'Sign Up',
                                      style: h2.copyWith(
                                        color: white,
                                        fontSize: 15,
                                      ),
                                    ),
                            ),
                          ),
                          AnimatedSwitcher(
                            duration: const Duration(milliseconds: 180),
                            child: _isLoading
                                ? Padding(
                                    padding: const EdgeInsets.only(top: 8),
                                    child: Text(
                                      _loadingMessage,
                                      key: ValueKey(_loadingMessage),
                                      style: body.copyWith(
                                        fontSize: 12,
                                        color: Colors.black54,
                                        fontWeight: FontWeight.w600,
                                      ),
                                      textAlign: TextAlign.center,
                                    ),
                                  )
                                : const SizedBox.shrink(),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),
                    TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: Text(
                        'Already have an account? Login',
                        style: body.copyWith(
                          fontSize: 15,
                          color: Colors.blueGrey,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        const Expanded(
                          child: Divider(color: textfieldColor, thickness: 1.2),
                        ),
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 10),
                          child: Text(
                            'or continue with',
                            style: body.copyWith(
                              fontSize: 14,
                              color: Colors.blueGrey,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ),
                        const Expanded(
                          child: Divider(color: textfieldColor, thickness: 1.2),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        InkWell(
                          borderRadius: BorderRadius.circular(14),
                          onTap: () {},
                          child: Container(
                            height: 52,
                            width: 52,
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: white,
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(
                                color: textfieldColor,
                                width: 1.6,
                              ),
                            ),
                            child: Image.asset(
                              'assets/apple.png',
                              fit: BoxFit.contain,
                            ),
                          ),
                        ),
                        const SizedBox(width: 16),
                        InkWell(
                          borderRadius: BorderRadius.circular(14),
                          onTap: _isLoading ? null : _signupWithGoogle,
                          child: Container(
                            height: 52,
                            width: 52,
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: white,
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(
                                color: textfieldColor,
                                width: 1.6,
                              ),
                            ),
                            child: Image.asset(
                              'assets/google.png',
                              fit: BoxFit.contain,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 24),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
