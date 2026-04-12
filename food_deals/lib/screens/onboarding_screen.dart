import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/login_screen.dart';
import 'package:food_deals/screens/signup_screen.dart';

class OnboardingScreen extends StatelessWidget {
  const OnboardingScreen({super.key});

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
          Padding(
            padding: EdgeInsets.symmetric(horizontal: 22),
            child: Column(
              children: [
                SizedBox(height: 50),
                Image.asset(
                  "assets/food.png",
                  height: 400,
                  width: 360,
                  fit: BoxFit.cover,
                ),
                SizedBox(height: 0),
                Text(
                  "Find the Best Deals in Your City!",
                  style: h1,
                  textAlign: TextAlign.center,
                ),
                Text(
                  "Satisfy your cravings without breaking the bank and jump into a world of savings.",
                  style: body,
                  textAlign: TextAlign.center,
                ),
                SizedBox(height: 50),
                Row(
                  children: [
                    SizedBox(
                      height: 60,
                      width: 160,
                      child: ElevatedButton(
                        onPressed: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (context) => const SignupScreen(),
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
                    SizedBox(width: 20),
                    SizedBox(
                      height: 60,
                      width: 160,
                      child: ElevatedButton(
                        onPressed: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (context) => const LoginScreen(),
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
              ],
            ),
          ),
        ],
      ),
    );
  }
}
