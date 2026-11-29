# XAUUSD demo Telegram messages

All timestamps are IST. Dollar balances and risk limits refer to the virtual evaluation. Every fill is tied to an MT5 deal.

| Message | What it says |
| --- | --- |
| **Evaluation started** | Evaluation started. Waiting for the XAUUSD market to open. Includes the attempt number, virtual balance, target, equity peak, UTC daily anchor and open-position count. |
| **Evaluation active** | Evaluation active. Includes the current virtual evaluation figures. |
| **Entry filled** | Strategy, direction, fill size, fill price, exact entry time, floating P&L when the position is available at the poll, and the latest Atlas demo state. Each field has its own line. |
| **Exit filled** | Strategy, original direction, fill size and price, exact entry and exit times, net booked P&L for the position through that exit, and the latest Atlas demo state. |
| **Evaluation account breached** | Attempt number and reason. Includes virtual balance, equity, equity floor where applicable and the number of open positions. New entries stopped. A fresh attempt starts when the demo is flat and verified, within the test window. |
| **Fresh evaluation started** | Attempt number, virtual balance of $5,000 and $5,150 target. Previous breach remains recorded. Demo positions and pending orders are clear. |
| **Evaluation target reached** | Evaluation target reached. New entries stopped. Funded and payout checks are separate. |
| **Evaluation entry window closed** | Evaluation entry window closed. Includes the last available virtual evaluation figures. |

The breach reasons are **daily equity loss limit**, **trailing equity loss limit** and **30-day inactivity limit**. If the journal write fails, the status message still identifies the breach and says that a fresh demo attempt requires a flat, verified account.

Floating P&L is the position's profit plus swap at the notifier's poll. A position that closed before the poll or an unavailable position query is labeled explicitly. Realized P&L adds the fees, commission and swap from all known fills on that position through the displayed exit. The Atlas line uses the current demo EA state, which can differ from the state at the time of a historical fill.

## Trading issues

- **MT5 terminal unavailable**
- **EA status missing or stale**
- **EA start has not been confirmed**
- **MT5 automated trading permission is off**
- **MT5 deal history unavailable**
- **Expected demo account could not be verified**
- **Evaluation start could not be verified. Entries blocked.**
- **EA run identity could not be saved. Entries blocked.**
- **EA restarted. Account reconciliation required.**
- **Unexpected position. Entries blocked.**
- **Unexpected pending orders. Entries blocked.**
- **Midnight equity unverified. Entries blocked.**
- **Connection lost with exposure. Entries blocked.**

Format previews are headed **TEST ONLY · XAUUSD demo message formats**. They state that no trade, breach or reset occurred.
