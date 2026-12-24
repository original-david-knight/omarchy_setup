import QtQuick
import Quickshell
import "Agents" as Agents

ShellRoot {
  id: test
  property int step: 0
  property int ticks: 0
  property var staleSection: null
  property var staleAgySection: null
  property var staleCodexSection: null
  property bool screenshotDone: false
  property bool agyScreenshotDone: false

  function check(condition, message) { if (!condition) throw new Error(message) }
  function named(item, name) {
    if (!item) return null
    if (item.objectName === name) return item
    for (var i = 0; i < item.children.length; i++) {
      var found = named(item.children[i], name)
      if (found) return found
    }
    return null
  }
  function status(email) { return named(panel.accountRow, "signInStatus:" + email) }
  function day(ms) { return Qt.formatDateTime(new Date(ms), "MMM d") }

  Window {
    id: window
    visible: true
    width: 480
    height: 900
    Agents.Panel { id: panel; x: 24; y: 24 }
  }

  Timer {
    running: true
    repeat: true
    interval: 30
    onTriggered: {
      try {
        test.check(++test.ticks < 300, "Agents test timed out at step " + test.step)
        if (test.step === 0) {
          if (!panel.inner || panel.inner.providers.length === 0 || panel.accounts.length !== 2) return
          test.check(test.named(panel, "signInAlert").visible,
                     "A sign-in that ends soon does not show on the closed panel's bar icon")
          panel.open()
          test.step = 1
        } else if (test.step === 1) {
          var row = panel.accountRow
          var agyRow = panel.agyQuotaRow
          var codexRow = panel.codexQuotaRow
          if (!row || !row.visible || panel.accounts.length !== 2) return
          if (!agyRow || !agyRow.visible || !panel.agyQuota || panel.agyQuota.limits.length !== 2) return
          if (!codexRow || !codexRow.visible) return

          // Claude section: account switch + unified orange remaining-quota bars, stock bars hidden.
          test.check(row.parent.provider && row.parent.provider.providerId === "claude",
                     "Account row is not in the Claude section")
          var siblings = row.parent.children
          var at = -1
          for (var s = 0; s < siblings.length; s++) if (siblings[s] === row) at = s
          test.check(at > 0 && siblings[at - 1].lit !== undefined, "Account row does not follow Claude's name row")
          var claudeHiddenStock = false
          for (var ch = at + 1; ch < siblings.length; ch++) {
            if (siblings[ch].spacing !== undefined && !siblings[ch].visible) claudeHiddenStock = true
          }
          test.check(claudeHiddenStock, "Stock Claude used-quota limits column was not hidden")
          row.parent.forceLayout()
          test.check(row.y > siblings[at - 1].y, "Account row sits above Claude's name row")

          var claudeWeeklyPct = test.named(row, "claudeLimitPct:Weekly")
          var claudeWeeklyMeter = test.named(row, "claudeMeter:Weekly")
          var claudeWeeklyFill = test.named(row, "claudeMeterFill:Weekly")
          test.check(claudeWeeklyPct && claudeWeeklyPct.text === "47%",
                     "Claude weekly remaining percent is wrong: " + (claudeWeeklyPct ? claudeWeeklyPct.text : "null"))
          test.check(claudeWeeklyMeter && claudeWeeklyFill && claudeWeeklyMeter.width > 0,
                     "Claude weekly remaining bar is not visible")
          test.check(Math.abs(claudeWeeklyFill.width / claudeWeeklyMeter.width - 0.47) < 0.01,
                     "Claude weekly bar does not show 47% remaining")
          test.check(Qt.colorEqual(claudeWeeklyFill.color, panel.claudeBarColor),
                     "Claude weekly bar is not orange")

          var claudeFablePct = test.named(row, "claudeLimitPct:Fable Weekly")
          var claudeFableMeter = test.named(row, "claudeMeter:Fable Weekly")
          var claudeFableFill = test.named(row, "claudeMeterFill:Fable Weekly")
          test.check(claudeFablePct && claudeFablePct.text === "4%",
                     "Claude Fable remaining percent is wrong: " + (claudeFablePct ? claudeFablePct.text : "null"))
          test.check(claudeFableMeter && claudeFableFill && claudeFableMeter.width > 0,
                     "Claude Fable remaining bar is not visible")
          test.check(Math.abs(claudeFableFill.width / claudeFableMeter.width - 0.04) < 0.01,
                     "Claude Fable bar does not show 4% remaining")
          test.check(Qt.colorEqual(claudeFableFill.color, panel.urgent),
                     "Claude Fable bar at 4% remaining should turn urgent")

          // Antigravity section: live remaining-quota bars in Antigravity color.
          test.check(agyRow.parent.provider && agyRow.parent.provider.providerId === "agy",
                     "Antigravity quota row is not in the Antigravity section")
          var agySiblings = agyRow.parent.children
          var agyAt = -1
          for (var a = 0; a < agySiblings.length; a++) if (agySiblings[a] === agyRow) agyAt = a
          test.check(agyAt > 0 && agySiblings[agyAt - 1].lit !== undefined,
                     "Antigravity quota row does not follow Antigravity's name row")
          var hiddenStock = false
          for (var h = agyAt + 1; h < agySiblings.length; h++) {
            if (agySiblings[h].spacing !== undefined && !agySiblings[h].visible) hiddenStock = true
          }
          test.check(hiddenStock, "Broken stock Antigravity limits column was not hidden")
          test.check(test.named(agyRow, "agyLimitPct:Weekly").text === "82.42%",
                     "Antigravity weekly remaining percent is wrong: " + test.named(agyRow, "agyLimitPct:Weekly").text)
          test.check(test.named(agyRow, "agyLimitPct:Session").text === "98.36%",
                     "Antigravity 5-hour remaining percent is wrong: " + test.named(agyRow, "agyLimitPct:Session").text)
          test.check(test.named(agyRow, "agyLimitReset:Weekly").text.indexOf("Refreshes in 126h") === 0,
                     "Antigravity weekly reset text is wrong: " + test.named(agyRow, "agyLimitReset:Weekly").text)
          test.check(test.named(agyRow, "agyLimitReset:Session").text.indexOf("Refreshes in 4h") === 0,
                     "Antigravity 5-hour reset text is wrong: " + test.named(agyRow, "agyLimitReset:Session").text)
          var agyWeeklyMeter = test.named(agyRow, "agyMeter:Weekly")
          var agyWeeklyFill = test.named(agyRow, "agyMeterFill:Weekly")
          test.check(agyWeeklyMeter && agyWeeklyFill && agyWeeklyMeter.width > 0,
                     "Antigravity weekly bar is not visible")
          test.check(Math.abs(agyWeeklyFill.width / agyWeeklyMeter.width - 0.8242) < 0.01,
                     "Antigravity weekly bar does not match 82.42% remaining")
          test.check(Qt.colorEqual(agyWeeklyFill.color, panel.agyBarColor),
                     "Antigravity weekly bar did not keep Antigravity color")
          var agySessionMeter = test.named(agyRow, "agyMeter:Session")
          var agySessionFill = test.named(agyRow, "agyMeterFill:Session")
          test.check(Math.abs(agySessionFill.width / agySessionMeter.width - 0.9836) < 0.01,
                     "Antigravity 5-hour bar does not match 98.36% remaining")

          // Codex section: unified magenta remaining-quota bars, stock bars hidden.
          test.check(codexRow.parent.provider && codexRow.parent.provider.providerId === "codex",
                     "Codex quota row is not in the Codex section")
          var codexSiblings = codexRow.parent.children
          var codexAt = -1
          for (var c = 0; c < codexSiblings.length; c++) if (codexSiblings[c] === codexRow) codexAt = c
          test.check(codexAt > 0 && codexSiblings[codexAt - 1].lit !== undefined,
                     "Codex quota row does not follow Codex's name row")
          var codexHiddenStock = false
          for (var kh = codexAt + 1; kh < codexSiblings.length; kh++) {
            if (codexSiblings[kh].spacing !== undefined && !codexSiblings[kh].visible) codexHiddenStock = true
          }
          test.check(codexHiddenStock, "Stock Codex used-quota limits column was not hidden")
          var codexPct = test.named(codexRow, "codexLimitPct:Monthly")
          var codexMeter = test.named(codexRow, "codexMeter:Monthly")
          var codexFill = test.named(codexRow, "codexMeterFill:Monthly")
          test.check(codexPct && codexPct.text === "75%",
                     "Codex remaining percent is wrong: " + (codexPct ? codexPct.text : "null"))
          test.check(codexMeter && codexFill && codexMeter.width > 0,
                     "Codex remaining bar is not visible")
          test.check(Math.abs(codexFill.width / codexMeter.width - 0.75) < 0.01,
                     "Codex bar does not show 75% remaining")
          test.check(Qt.colorEqual(codexFill.color, panel.codexBarColor),
                     "Codex bar is not magenta")
          test.check(!Qt.colorEqual(panel.claudeBarColor, panel.codexBarColor)
                     && !Qt.colorEqual(panel.claudeBarColor, panel.agyBarColor)
                     && !Qt.colorEqual(panel.codexBarColor, panel.agyBarColor),
                     "Provider bar colors must be distinct")

          // All three providers share identical bar height.
          test.check(claudeWeeklyMeter.height === agyWeeklyMeter.height
                     && codexMeter.height === agyWeeklyMeter.height,
                     "Quota bars do not share the same height across providers")

          var ends = JSON.parse(Quickshell.env("AGENTS_TEST_SIGN_IN_ENDS"))
          var statusA = test.status("a@example.com")
          var statusB = test.status("b@example.com")
          test.check(statusA.visible && statusA.text === "Signed in until " + test.day(ends.later),
                     "Current sign-in status is wrong: " + statusA.text)
          test.check(statusB.visible && statusB.text === "Sign-in ends " + test.day(ends.soon) + ", in 4 days",
                     "Ending sign-in status is wrong: " + statusB.text)
          test.check(String(statusA.color) === String(panel.dim) && Qt.colorEqual(statusB.color, panel.urgent),
                     "Only the ending sign-in should be urgent")
          test.check(statusA.width >= statusA.implicitWidth && statusB.width >= statusB.implicitWidth,
                     "Sign-in status is cut off")

          if (Quickshell.env("AGENTS_TEST_SEPARATE_POPUP") === "1") {
            test.check(row.QsWindow.window !== window, "Account row stayed in the bar window")
            test.check(agyRow.QsWindow.window !== window, "Antigravity row stayed in the bar window")
            test.check(codexRow.QsWindow.window !== window, "Codex row stayed in the bar window")
          }
          test.named(row, "accountButton:b@example.com").hovered(true)
          test.step = 2
        } else if (test.step === 2) {
          var button = test.named(panel.accountRow, "accountButton:b@example.com")
          if (!panel.quotaSnapshots["b@example.com"]) return
          test.check(button.tooltipText.indexOf("General weekly: 80% left") >= 0,
                     "Other account's general quota is missing on hover")
          test.check(button.tooltipText.indexOf("Fable weekly: 40% left") >= 0,
                     "Other account's Fable quota is missing on hover")
          test.check(panel.accounts[0].active && !panel.accounts[1].active,
                     "Hover changed the active account")
          var screenshot = Quickshell.env("AGENTS_TEST_SCREENSHOT") || ""
          var agyShot = Quickshell.env("AGENTS_TEST_AGY_SCREENSHOT") || ""
          test.screenshotDone = (screenshot === "")
          test.agyScreenshotDone = (agyShot === "")
          if (screenshot !== "") {
            panel.inner.column.grabToImage(function(result) {
              test.screenshotDone = result.saveToFile(screenshot)
            })
          }
          if (agyShot !== "") {
            panel.agyQuotaRow.parent.grabToImage(function(result) {
              test.agyScreenshotDone = result.saveToFile(agyShot)
            })
          }
          test.step = (screenshot !== "" || agyShot !== "") ? 3 : 4
        } else if (test.step === 3) {
          if (!test.screenshotDone || !test.agyScreenshotDone) return
          test.step = 4
        } else if (test.step === 4) {
          test.named(panel.accountRow, "signInRenew:b@example.com").clicked()
          panel.open()
          panel.useAccount(panel.accounts[1])
          test.step = 5
        } else if (test.step === 5) {
          if (panel.switching || !panel.accounts[1].active) return
          test.check(!panel.accounts[0].active, "Old account still marked active")
          test.check(!test.named(panel, "signInAlert").visible, "Bar icon alerts though every sign-in is current")
          test.staleSection = panel.accountRow.parent
          test.staleAgySection = panel.agyQuotaRow.parent
          test.staleCodexSection = panel.codexQuotaRow.parent
          // The stock panel drops every agent section while adding one and
          // builds them anew afterwards.
          panel.inner.addStage = "pick"
          test.step = 6
        } else if (test.step === 6) {
          if ((panel.accountRow && panel.accountRow.visible)
              || (panel.agyQuotaRow && panel.agyQuotaRow.visible)
              || (panel.codexQuotaRow && panel.codexQuotaRow.visible)) return
          panel.inner.addStage = ""
          test.step = 7
        } else if (test.step === 7) {
          var again = panel.accountRow
          var agyAgain = panel.agyQuotaRow
          var codexAgain = panel.codexQuotaRow
          if (!again || !again.visible || !agyAgain || !agyAgain.visible || !codexAgain || !codexAgain.visible) return
          test.check(again.parent !== test.staleSection && again.parent.provider.providerId === "claude",
                     "Account row was not placed in the rebuilt Claude section")
          test.check(agyAgain.parent !== test.staleAgySection && agyAgain.parent.provider.providerId === "agy",
                     "Antigravity quota row was not placed in the rebuilt Antigravity section")
          test.check(codexAgain.parent !== test.staleCodexSection && codexAgain.parent.provider.providerId === "codex",
                     "Codex quota row was not placed in the rebuilt Codex section")

          var past = Date.now() - 86400000
          panel.accounts = [
            { email: "c@example.com", active: false, signInState: "expired", signInExpiresAt: past },
            { email: "d@example.com", active: true, signInState: "overdue", signInExpiresAt: past + 864000000 }]
          test.check(test.named(panel, "signInAlert").visible, "Bar icon does not alert for an expired sign-in")
          test.check(test.status("c@example.com").text === "Sign-in expired " + test.day(past),
                     "Expired sign-in status is wrong: " + test.status("c@example.com").text)
          test.check(test.status("d@example.com").text === "Renewal overdue",
                     "Overdue sign-in status is wrong: " + test.status("d@example.com").text)
          test.check(Qt.colorEqual(test.status("c@example.com").color, panel.urgent)
                     && Qt.colorEqual(test.status("d@example.com").color, panel.urgent),
                     "Expired and overdue sign-ins should be urgent")
          test.named(panel.accountRow, "accountButton:c@example.com").clicked()
          test.check(!panel.opened, "Panel stayed open over the sign-in terminal")
          panel.addAccount()
          test.step = 8
          console.log("AGENTS PANEL TEST PASSED")
          Qt.quit()
        }
      } catch (e) {
        console.error("AGENTS PANEL TEST FAILED: " + e.message)
        Qt.quit()
      }
    }
  }
}
