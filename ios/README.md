# AlQuran for iPhone

This Xcode project wraps the bundled reader in WebKit and uses Core Location for travel updates. The iPhone app and the Home Screen website have separate permissions and settings.

## Install on your iPhone

1. Download and extract the whole [iphone-travel branch](https://github.com/Barzandh/alquran/archive/refs/heads/iphone-travel.zip). Keep the web files next to the ios directory.
2. On a Mac with Xcode compatible with your iPhone, open **ios/AlQuran.xcodeproj**. Choose the AlQuran target, **Signing & Capabilities**, then your Apple development team. Leave automatic signing on. If the identifier is unavailable, use a unique one.
3. Select the connected iPhone, then **Product → Run**. Follow any trust and Developer Mode prompts. The target supports iPhone running iOS 16.4 or later. This is a development build. It is unsigned until you select your team and build for the device.
4. Open **Prayer → Use my location → Always use my location**. Accept Apple's location prompt. If the first prompt only offers When In Use, use the **iPhone settings** button to select **Location → Always** when available. Keep Background App Refresh enabled.
5. Under **More → Reminders**, allow notifications and enable the prayers you want. Turn off duplicate alerts in the website if both copies are installed.

## What happens during travel

While visible, AlQuran requests current positions. With Always permission, iOS can wake the app for significant location changes. The native scheduler recalculates enabled prayer-based alerts on the phone, including offsets, selected weekdays and mute settings. It runs without the reader window or an internet connection. It keeps the latest selected location and settings on the device. Selecting a city manually or turning location off stops monitoring.

The city shown is the nearest supported prayer timetable. Moving within the same area can leave the label unchanged. Delivery timing depends on iOS and network coverage. Force-quitting, turning off Background App Refresh or revoking access can prevent background updates. Open the app again after a force-quit. This is not continuous background GPS.

The app queues the next 60 prayer-based alerts within a 14-day window. It refills on opening, returning, relevant settings changes and location updates. Open periodically before the queue runs out. Local alerts use the iPhone notification sound or silent mode. Other reminder types use the in-app tools. Streaming audio needs connectivity. Existing Safari data is separate.

## Verification

The GitHub workflow builds for Simulator and exercises the offline reader, a simulated city change and the native prayer engine. Simulator checks cannot prove delivery while traveling with a locked physical phone. For a device check, enable an upcoming prayer reminder, leave the app in the background, travel into a different timetable area and compare the notification city and time against the new timetable before reopening. Avoid swiping the app away.
