import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/login_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:food_deals/widgets/responsive.dart';

class OnboardingScreen extends StatelessWidget {
  const OnboardingScreen({
    super.key,
    this.apiService,
    this.enableLocationLookup = true,
    this.enableMap = true,
  });

  final ApiService? apiService;
  final bool enableLocationLookup;
  final bool enableMap;

  static const _headline = 'Find the Best Deals in Your City!';
  static const _subhead =
      'Satisfy your cravings without breaking the bank and jump into a world '
      'of savings.';

  void _openSignup(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => SignupScreen(
          apiService: apiService,
          enableLocationLookup: enableLocationLookup,
          enableMap: enableMap,
        ),
      ),
    );
  }

  void _openLogin(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => LoginScreen(
          apiService: apiService,
          enableLocationLookup: enableLocationLookup,
          enableMap: enableMap,
        ),
      ),
    );
  }

  Widget _getStartedButton(BuildContext context) {
    return SizedBox(
      height: 60,
      width: 160,
      child: ElevatedButton(
        onPressed: () => _openSignup(context),
        style: ElevatedButton.styleFrom(
          backgroundColor: primary,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(30),
          ),
        ),
        child: Text(
          "Get Started",
          style: h2.copyWith(color: white, fontSize: 15),
        ),
      ),
    );
  }

  Widget _loginButton(BuildContext context) {
    return SizedBox(
      height: 60,
      width: 160,
      child: ElevatedButton(
        onPressed: () => _openLogin(context),
        style: ElevatedButton.styleFrom(
          backgroundColor: textfieldColor,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(30),
          ),
        ),
        child: Text("Login", style: h2.copyWith(color: black, fontSize: 15)),
      ),
    );
  }

  /// Decorative shapes bleeding off the corners, shared by both layouts.
  List<Widget> _backdrop() {
    return [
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
      Positioned(
        bottom: -120,
        left: -264,
        child: Container(
          height: 372,
          width: 372,
          decoration: BoxDecoration(
            border: Border.all(color: textfieldColor, width: 2),
          ),
        ),
      ),
      Positioned(
        bottom: -150,
        left: -210,
        child: Transform.rotate(
          angle: -1.0281, // -27.09 degrees in radians
          child: Container(
            height: 372,
            width: 372,
            decoration: BoxDecoration(
              border: Border.all(color: textfieldColor, width: 2),
            ),
          ),
        ),
      ),
    ];
  }

  /// Phone layout: hero stacked above the copy, everything centred.
  Widget _narrowLayout(BuildContext context) {
    final screenHeight = MediaQuery.of(context).size.height;
    final heroHeight = screenHeight < 700 ? 280.0 : 400.0;
    final buttonSpacing = screenHeight < 700 ? 16.0 : 20.0;
    final verticalSpacing = screenHeight < 700 ? 28.0 : 50.0;

    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 22),
        child: ConstrainedBox(
          constraints: BoxConstraints(
            minHeight: screenHeight - MediaQuery.of(context).padding.top,
          ),
          child: Column(
            children: [
              const SizedBox(height: 32),
              Image.asset(
                "assets/food.png",
                height: heroHeight,
                width: 360,
                fit: BoxFit.cover,
              ),
              Text(_headline, style: h1, textAlign: TextAlign.center),
              const SizedBox(height: 8),
              Text(_subhead, style: body, textAlign: TextAlign.center),
              SizedBox(height: verticalSpacing),
              Wrap(
                alignment: WrapAlignment.center,
                spacing: buttonSpacing,
                runSpacing: 12,
                children: [_getStartedButton(context), _loginButton(context)],
              ),
              const SizedBox(height: 24),
            ],
          ),
        ),
      ),
    );
  }

  /// Desktop layout: hero and copy side by side, the pair centred in the
  /// window. Stretching the phone column across a monitor left the right half
  /// empty and pushed the buttons below the fold.
  Widget _wideLayout(BuildContext context) {
    return SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 48, vertical: 40),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1100),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                Flexible(
                  flex: 5,
                  child: Image.asset(
                    "assets/food.png",
                    height: 460,
                    fit: BoxFit.contain,
                  ),
                ),
                const SizedBox(width: 64),
                Flexible(
                  flex: 4,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _headline,
                        style: h1.copyWith(fontSize: 44, height: 1.15),
                      ),
                      const SizedBox(height: 16),
                      Text(
                        _subhead,
                        style: body.copyWith(fontSize: 16, height: 1.5),
                      ),
                      const SizedBox(height: 40),
                      Wrap(
                        spacing: 20,
                        runSpacing: 12,
                        children: [
                          _getStartedButton(context),
                          _loginButton(context),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Stack(
        children: [
          ..._backdrop(),
          if (isWideLayout(context))
            _wideLayout(context)
          else
            _narrowLayout(context),
        ],
      ),
    );
  }
}
