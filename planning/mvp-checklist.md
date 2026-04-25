# FoodDeals MVP Checklist

## Core Loop

- [x] Search routes into the map/results experience
- [x] Deal detail supports save, share, and claim
- [ ] Search ranking feels smart for real user queries
- [ ] Nearby results consistently show real seeded restaurants
- [ ] A user can go from search to redeem without confusion

## Data Coverage

- [x] McDonald's pipeline is usable end to end
- [ ] Wendy's deal data is reliable and refreshed
- [ ] Burger King deal data is reliable and refreshed
- [ ] At least 3 chains feel populated every day

## Recommendation Quality

- [x] Protein/$ ranking is wired through the app
- [x] Lean protein ranking is wired through the app
- [ ] Search understands aliases like `whopper`, `big mac`, `frosty`
- [ ] Multi-token searches like `cheap chicken` or `high protein burger` return sensible results
- [ ] Query/ranking behavior is covered by regression tests

## Reliability

- [x] Nearby auto-seeding works for new areas
- [ ] Full app flow is covered by a small smoke test suite
- [ ] Empty states and slow-network states are clean
- [ ] Backend paths needed by TestFlight do not depend on a laptop

## Current Push

- [x] Started MVP search quality pass in the client ranking layer
- [ ] Validate search behavior for McDonald's, Burger King, and Wendy's on-device
- [ ] QA the full search -> detail -> redeem flow in the simulator
