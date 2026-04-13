import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/screens/onboarding_screen.dart';
import 'package:food_deals/services/api_service.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({required this.accessToken, super.key});

  final String accessToken;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _apiService = ApiService();

  bool _isLoading = false;
  bool _isDealsLoading = false;
  String? _error;
  List<String> _restaurants = [];
  List<String> _dealLines = [];
  String? _selectedRestaurant;

  Future<void> _logout() async {
    try {
      await Supabase.instance.client.auth.signOut();
    } catch (_) {
      // If Supabase is not initialized, still return user to onboarding.
    }

    if (!mounted) {
      return;
    }

    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute(builder: (context) => const OnboardingScreen()),
      (route) => false,
    );
  }

  Future<void> _fetchRestaurants() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final restaurants = await _apiService.getRestaurants(
        accessToken: widget.accessToken,
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _restaurants = restaurants;
      });
    } catch (e) {
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _fetchDealsForRestaurant(String restaurantName) async {
    setState(() {
      _isDealsLoading = true;
      _error = null;
      _selectedRestaurant = restaurantName;
      _dealLines = [];
    });

    try {
      final lines = await _apiService.getDealsTextLines(
        accessToken: widget.accessToken,
        food: 'burger',
        metric: 'lean_protein',
        topN: 10,
        offset: 0,
      );

      if (!mounted) {
        return;
      }

      setState(() {
        _dealLines = lines;
      });
    } catch (e) {
      if (!mounted) {
        return;
      }
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    } finally {
      if (mounted) {
        setState(() {
          _isDealsLoading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Home'),
        backgroundColor: primary,
        foregroundColor: white,
        actions: [
          IconButton(
            onPressed: _logout,
            icon: const Icon(Icons.logout),
            tooltip: 'Logout',
          ),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: double.infinity,
              child: ElevatedButton(
                onPressed: _isLoading ? null : _fetchRestaurants,
                style: ElevatedButton.styleFrom(
                  backgroundColor: primary,
                  padding: const EdgeInsets.symmetric(vertical: 14),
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
                    : const Text('Get Restaurants'),
              ),
            ),
            const SizedBox(height: 16),
            if (_error != null)
              Text(_error!, style: body.copyWith(color: Colors.red)),
            if (_restaurants.isEmpty && !_isLoading && _error == null)
              Text(
                'No restaurants loaded yet.',
                style: body.copyWith(color: Colors.black54),
              ),
            if (_restaurants.isNotEmpty)
              Expanded(
                child: ListView.builder(
                  itemCount: _restaurants.length,
                  itemBuilder: (context, index) {
                    return Card(
                      child: ListTile(
                        leading: const Icon(Icons.restaurant),
                        title: Text(_restaurants[index]),
                        subtitle: const Text('Tap to load burger deals'),
                        onTap: _isDealsLoading
                            ? null
                            : () =>
                                  _fetchDealsForRestaurant(_restaurants[index]),
                      ),
                    );
                  },
                ),
              ),
            const SizedBox(height: 10),
            if (_isDealsLoading) const LinearProgressIndicator(color: primary),
            if (_selectedRestaurant != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  'Deals output for selected restaurant: $_selectedRestaurant',
                  style: body.copyWith(fontWeight: FontWeight.w600),
                ),
              ),
            if (_dealLines.isNotEmpty)
              Expanded(
                child: Container(
                  width: double.infinity,
                  margin: const EdgeInsets.only(top: 8),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: textfieldColor.withValues(alpha: 0.3),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: textfieldColor),
                  ),
                  child: SingleChildScrollView(
                    child: SelectableText(
                      _dealLines.join('\n'),
                      style: body.copyWith(fontFamily: 'monospace'),
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
