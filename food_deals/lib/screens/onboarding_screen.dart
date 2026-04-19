import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/login_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';
import 'package:food_deals/services/api_service.dart';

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

  @override
  Widget build(BuildContext context) {
    final screenHeight = MediaQuery.of(context).size.height;
    final heroHeight = screenHeight < 700 ? 280.0 : 400.0;
    final buttonSpacing = screenHeight < 700 ? 16.0 : 20.0;
    final verticalSpacing = screenHeight < 700 ? 28.0 : 50.0;

    return Scaffold(
      body: Stack(
        children: [
          Positioned(
            top: -330,
            right: -330,
            child: Container(
              height: 600,
              width: 600,
              decoration: BoxDecoration(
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
          SafeArea(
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
                    Text(
                      "Find the Best Deals in Your City!",
                      style: h1,
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 8),
                    Text(
                      "Satisfy your cravings without breaking the bank and jump into a world of savings.",
                      style: body,
                      textAlign: TextAlign.center,
                    ),
                    SizedBox(height: verticalSpacing),
                    Wrap(
                      alignment: WrapAlignment.center,
                      spacing: buttonSpacing,
                      runSpacing: 12,
                      children: [
                        SizedBox(
                          height: 60,
                          width: 160,
                          child: ElevatedButton(
                            onPressed: () {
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
                            },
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
                        ),
                        SizedBox(
                          height: 60,
                          width: 160,
                          child: ElevatedButton(
                            onPressed: () {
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
                            },
                            style: ElevatedButton.styleFrom(
                              backgroundColor: textfieldColor,
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(30),
                              ),
                            ),
                            child: Text(
                              "Login",
                              style: h2.copyWith(color: black, fontSize: 15),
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
