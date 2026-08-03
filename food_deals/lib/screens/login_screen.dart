import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/home_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/widgets/responsive.dart';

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
                    Text('Login Here', style: h2),
                    const SizedBox(height: 10),
                    Text(
                      'Welcome back! Please login to your account',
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
                    const SizedBox(height: 10),
                    Align(
                      alignment: Alignment.centerRight,
                      child: TextButton(
                        onPressed: () {},
                        child: Text(
                          'Forgot Password?',
                          style: body.copyWith(
                            fontSize: 15,
                            color: primary,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(height: 20),
                    SizedBox(
                      height: 60,
                      width: 250,
                      child: ElevatedButton(
                        onPressed: _isLoading ? null : _login,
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
                                'Login',
                                style: h2.copyWith(color: white, fontSize: 15),
                              ),
                      ),
                    ),
                    const SizedBox(height: 20),
                    TextButton(
                      onPressed: () {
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
                      },
                      child: Text(
                        'Create New Account',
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
                        Expanded(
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
                        Expanded(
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
                          onTap: _isLoading ? null : _loginWithGoogle,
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
