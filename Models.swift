import Foundation
precondition(aygAppIcons.first?.name == xtgBrandIconName)
precondition(aygAppIcons.count == 13 && Set(aygAppIcons.map(\.name)).count == 13)
precondition(aygAppIcons[1].name == "AYGChibi2Icon")
precondition(AYGAccountLimit.needsBackupReminder(accountCount: 6))
precondition(!AYGAccountLimit.needsBackupReminder(accountCount: 5))
let defaults = try JSONDecoder().decode(AYGCustomizationSettings.self, from: Data("{}".utf8))
precondition(defaults == .default)
var custom = defaults
custom.displayGhostStatus = true
custom.deletedMark = .eyeCrossed
let back = try JSONDecoder().decode(AYGCustomizationSettings.self, from: JSONEncoder().encode(custom))
precondition(back == custom)
precondition(AYGCustomizationSettings.deletedMarkColorValue(0) == nil)
precondition(AYGCustomizationSettings.deletedMarkColorValue(100) == nil)
print("OK",aygAppIcons.map(\.title))
