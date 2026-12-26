# Roadmap

## Phase 1: private beta, one user

| # | Milestone | Status |
|---|---|---|
| 1 | Data model, login, plan packages, import and export | Done |
| 2 | Workout logging, offline queue, rest timer | Done |
| 3 | Post-workout report and progression engine | Done |
| 4 | Plan editors, exercise library, past sessions | Done |
| 5 | Recipes, weekly menu, shopping list, prep | Done |
| 6 | Claude connector, authoring guide, Analyze button | Done |
| 7 | Phone polish, deployment, backups, README | Built; first deployment to do |

Left in milestone 7:

- [ ] DNS records, and the API running on the droplet
- [ ] The app running on Vercel
- [ ] Check on the phone: home-screen icon, screen stays awake, offline sets arrive
- [ ] Connect Claude to the public address and analyze one workout

## Phase 2: before going public

Not planned in detail yet, and in no fixed order.

- Garmin, if it proves possible: FIT workout export first, then Garmin's developer programme, then a
  Connect IQ watch app
- Sign-up, email verification and password reset
- Subscriptions and billing
- ChatGPT support, which needs an OAuth server
- A React Native app on the same API
- Background jobs, caching and automated backups, if needed by then
- Hosting review: Vercel's Hobby plan is for non-commercial use only
