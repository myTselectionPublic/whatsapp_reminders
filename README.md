# WhatsApp Unread Reminders

[![Open your Home Assistant instance and add this repository to HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?repository=myTselectionPublic%2Fwhatsapp_reminders&category=integration)

[Installation](#installation) · [Settings](#settings) · [Test the reminders](#test-the-reminders) · [Troubleshooting](#troubleshooting) · [Releases](https://github.com/myTselectionPublic/whatsapp_reminders/releases)

Get one reminder for all outstanding WhatsApp conversations every five minutes. Read the messages on your phone to stop the reminders automatically, or tap **Stop reminders** to leave them unread and silence the current alert.

> **Already using FaserF WhatsApp?** Install or update only `custom_components/whatsapp_reminders`. Keep the original `whatsapp` integration and `whatsapp-gateway` running unchanged. Turn off automatic **Mark as read** in FaserF.

## What you need

| Component | What to do |
| --- | --- |
| [FaserF WhatsApp](https://github.com/FaserF/ha-whatsapp) (`whatsapp`) | Keep it installed and connected. It supplies incoming events, the gateway URL, session ID and API key. |
| WhatsApp Gateway | Keep the existing linked session, image, ports and volumes. No Docker Compose changes or new pairing are needed. |
| Home Assistant Companion app | Enable notifications and verify the phone's `notify.mobile_app_…` action under **Developer Tools → Actions**. |
| WhatsApp Unread Reminders (`whatsapp_reminders`) | Install this separate custom integration and select one FaserF account and one mobile notification target. |

The reminders integration uses FaserF's existing API key. It requires no daily one-time code, separate login, extra container, blueprint or automation. Disable any older reminder automation to avoid duplicate alerts.

## How reminders work

> **WhatsApp · 5 unread messages**
>
> From Maya (2) · Leo · Ava · +1 more
>
> **Stop reminders**

- **One shared timer.** The first eligible message starts the wait. Once it reaches the configured delay, the integration checks all tracked conversations and sends one overview. New messages can appear in that overview before reaching their own delay. They cannot trigger an extra alert between repeats.
- **Short sender list.** Each overview shows the total number of pending messages and up to three sender names. Numbers in parentheses show multiple messages from one sender. “+1 more” means one additional sender. If a display name is unavailable, the alert shows “Unknown sender”.
- **Read detection.** Reading a message on any linked device removes it from the next overview once the gateway reports the receipt. When the last tracked message clears, reminders stop. By default Home Assistant also asks the phone to clear the tagged notification.
- **Restart recovery.** Pending IDs, the last send time and the latest notification action survive a normal Home Assistant restart or integration reload. The integration tracks new incoming events while enabled. It does not import your existing WhatsApp inbox.

For example, if Maya writes at 10:00 and Leo writes at 10:03, the default first reminder arrives around 10:05 with both names. If you read Maya's chat at 10:06, only Leo appears at 10:10. If you read both chats, there is no 10:10 reminder.

### Stop or pause reminders

| Action | Result |
| --- | --- |
| Tap **Stop reminders** on the latest notification | Stops repeats for every message counted in that overview, including those under “+N more”. WhatsApp leaves them unread. Later arrivals stay eligible, even in the same chat. |
| Swipe away the notification | Dismisses it on the device. Scheduled reminders continue. |
| Turn off `switch.whatsapp_unread_reminders` | Stops tracking and clears the pending queue. Turn it back on to track new messages. |

On iPhone, touch and hold the notification to reveal **Stop reminders**. On Apple Watch, open the notification and scroll to the actions. Only the latest overview's button is active. The action needs a connection back to Home Assistant.

## Installation

### Install with HACS

1. [Add this repository to HACS](https://my.home-assistant.io/redirect/hacs_repository/?repository=myTselectionPublic%2Fwhatsapp_reminders&category=integration) or open **HACS → ⋮ → Custom repositories**. Enter `https://github.com/myTselectionPublic/whatsapp_reminders`, select **Integration** and choose **Add**.
2. Find **WhatsApp Unread Reminders** in HACS and download the latest release. Restart Home Assistant.
3. For a first installation, open **Settings → Devices & services → Add integration**. Select **WhatsApp Unread Reminders**, choose the FaserF account and the phone's notification action, then save.


### Manual installation on Home Assistant Container

1. Confirm your existing FaserF integration receives messages. Turn off automatic **Mark as read** and check for automations that mark messages read.
2. Extract the release ZIP. Copy the complete `custom_components/whatsapp_reminders` folder into your persistent Home Assistant configuration. Leave `custom_components/whatsapp` untouched.
3. Restart Home Assistant. For a container named `homeassistant`, run these commands on the Docker host from the extracted ZIP or repository root. Substitute your container name if different.

   ```sh
   docker cp ./custom_components/whatsapp_reminders homeassistant:/config/custom_components/
   docker restart homeassistant
   ```

4. Verify the file path inside the container is `/config/custom_components/whatsapp_reminders/manifest.json`. Go to **Settings → Devices & services → Add integration** and search for **WhatsApp Unread Reminders**.
5. Choose the FaserF account and the phone's notification action. Save the settings. One reminder configuration is supported per Home Assistant instance.

For Apple Watch alerts, enable Home Assistant notification mirroring under **Watch → Notifications** on your iPhone. Test with the phone locked and the watch worn and unlocked. Apple normally routes the alert to one device. See [Apple's notification routing guide](https://support.apple.com/en-us/108369).


## Settings

Open **Settings → Devices & services → WhatsApp Unread Reminders → Configure**.

| Setting | Default | Effect |
| --- | --- | --- |
| First reminder delay | 5 minutes | Minimum age of the message that triggers the first alert. |
| Repeat interval | 5 minutes | Minimum time between alerts across all chats. |
| Maximum reminders | 0 | Unlimited. A positive value caps the total alerts in a shared series, including the first. |
| Read check interval | 30 seconds | How often to check the gateway while messages are pending. |
| Exclude group chats | On | Track direct messages only. Test group receipts before relying on them. |
| Excluded numbers or chat IDs | Empty | Comma-separated international phone numbers with country codes or full WhatsApp chat IDs. |
| Quiet hours | 22:00–07:00 | Uses Home Assistant local time. Set both times equal to disable. |
| Show sender names and counts | On | Turn off to hide names and individual counts. The total stays visible. |
| Show message text | Off | Include up to 200 characters from one eligible message when available. |
| Clear notification after reading | On | Request removal of the shared notification when its messages clear. |
| Increase volume using iOS Critical Alerts | Off | Allow later reminders to sound even in Silent mode or Focus. |
| Normal reminders before the first critical alert | 3 | The fourth reminder is the first with an explicit volume. |
| First critical alert volume | 40% | Absolute volume requested for the first critical alert. |
| Volume increase | 10 percentage points | Amount added at each increase. |
| Increase after this many alerts at each volume | 1 | Set to 2 to play twice at each volume before increasing. |
| Maximum critical alert volume | 80% | Later alerts remain at this level until the series ends. |

During quiet hours, read checks continue. When quiet hours end, the next eligible check sends one current overview without replaying missed alerts. The maximum resets when the messages in the last overview have been cleared or stopped.

**Muted chats require manual exclusion.** The stock gateway does not reliably expose WhatsApp mute settings. If a phone number does not match, use the chat ID in `raw.key.remoteJid` from the `whatsapp_message_received` event. That event may contain private messages and numbers. Keep it private.

### Increase reminder volume on iPhone

**Critical Alerts can sound through Silent mode and Do Not Disturb.** This option starts off, including on upgrade. To use it, allow **Critical Alerts** for Home Assistant in your iPhone notification settings. Then turn on **Increase volume using iOS Critical Alerts** in the integration's **Configure** screen. Home Assistant quiet hours still suppress reminders.

With the default timing and escalation settings, reminders 1–3 use your normal notification sound. Reminder 4 requests 40% volume, then 50%, 60%, 70% and finally 80% for reminder 8 and later. iOS controls the initial normal volume, so choose a starting percentage that makes sense for your phone. The integration does not adjust your device's volume settings or independently control Apple Watch volume.

The shared counter advances only when Home Assistant successfully sends a reminder. Polls, failed sends and quiet hours do not advance it. The counter survives reloads and restarts. Clearing the series or tapping **Stop reminders** resets it. If you enable escalation during a series, previously sent reminders count toward the threshold.

Keep the maximum reminder count above the number of normal reminders or use 0 for unlimited. The volume cap must be at least the first critical volume. iOS can keep earlier critical alerts visible even when the integration sends a replacement or clear request. See the [Companion app Critical Alerts guide](https://companion.home-assistant.io/docs/notifications/critical-notifications/) and [notification replacement limits](https://companion.home-assistant.io/docs/notifications/notifications-basic/#replacing).

## Test the reminders

Leave volume escalation off for this test. Temporarily set the first delay and repeat to **1 minute**, polling to **5 seconds**, maximum reminders to **2**, and both quiet times to **00:00**.

1. Ask two contacts to send direct messages a few seconds apart. Keep both chats closed on all devices. Expect one overview after about a minute.
2. Read one chat. The second overview should show only the remaining sender. Read that chat and check that the pending count reaches zero.
3. Repeat with fresh messages. Tap **Stop reminders** on the first overview and leave the chats unread. No second alert should arrive for those messages.
4. Have a contact send another message. Confirm that reminders resume for the new message. Restore your preferred settings.

## Home Assistant entities

| Default entity ID | Purpose |
| --- | --- |
| `sensor.whatsapp_pending_messages` | Number of messages still tracked for reminders. |
| `sensor.whatsapp_pending_conversations` | Number of distinct tracked conversations. |
| `sensor.whatsapp_reminder_status` | Current activity or reason reminders are paused. |
| `binary_sensor.whatsapp_reminder_authentication` | Whether the gateway accepts the existing API key. |
| `switch.whatsapp_unread_reminders` | Enable or disable tracking. Switching off forgets outstanding reminders. |

## Troubleshooting

Check **Developer Tools → States** for the reminder status.

| Status | What to check |
| --- | --- |
| `idle`, `watching` | Normal operation. The integration is waiting for messages or tracking them. |
| `disabled`, `auto_read` | Enable the reminder switch or disable automatic **Mark as read** in FaserF. |
| `missing_api_key`, `invalid_auth` | Check the API key in the original FaserF integration. Signing into the gateway web page will not fix an API key error. |
| `source_unavailable`, `disconnected`, `cannot_connect`, `wrong_session` | Check the selected FaserF entry, gateway connectivity and linked account. |
| `message_missing`, `unknown_status` | The gateway could not confirm a matching message or returned an unfamiliar status. The affected message does not trigger an alert. Three consecutive cache misses retire it. |
| `notify_failed` | Test the chosen action under **Developer Tools → Actions**. |
| `rate_limited`, `gateway_error`, `unsupported` | Increase the polling interval or check gateway compatibility and connectivity. |

If a notification stays visible after reading, check the pending count first. iOS may require recent Companion app use to remove an existing alert. See [notification clearing](https://companion.home-assistant.io/docs/notifications/notifications-basic/#clearing) and [actionable notifications](https://companion.home-assistant.io/docs/notifications/actionable-notifications/).

## Read status and privacy

The integration listens for `whatsapp_message_received` and uses the selected FaserF client's current API key on `/status` and `/chats/messages`. It matches incoming message IDs and treats read or played receipts (`_ack` or `status` of 4 or 5) as cleared. A missing read receipt can cause reminders to continue after you read a message. Use **Stop reminders** or set a finite maximum if this happens.

The gateway returns recent chat content in memory. The reminder store in Home Assistant's `.storage` retains chat identifiers, aliases, message IDs, notification metadata and timing. It does not store a second API key, sender display names or message bodies. Sender names and optional previews are sent to the mobile notification service and may appear on the lock screen. Disable both settings for a count-only alert. Protect your configuration backups.

Tested with Home Assistant 2026.12.2, the FaserF 2.1.11 client layout and gateway 2.3.3 route handlers using synthetic messages. Changes to FaserF's client or event format may affect compatibility.

## Removal

Turn off the reminder switch and remove **WhatsApp Unread Reminders** under **Settings → Devices & services**. Remove the download in HACS or, for a manual installation, delete only `custom_components/whatsapp_reminders`. Restart Home Assistant. Leave the original WhatsApp integration and gateway in place.
