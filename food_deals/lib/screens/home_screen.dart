import 'package:flutter/material.dart';
import 'package:food_deals/constants.dart';
import 'package:food_deals/services/api_service.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({required this.accessToken, super.key});

  final String accessToken;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _apiService = ApiService();

  bool _isLoading = false;
  String? _error;
  List<String> _restaurants = [];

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

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Home'),
        backgroundColor: primary,
        foregroundColor: white,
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
                      ),
                    );
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }
}
