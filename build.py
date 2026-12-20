#!/usr/bin/env python3
"""AyuGram 13.5 customization build with personal Telegram API credentials. Prepare the pinned tree, build with Xcode, verify the result."""
import argparse
from contextlib import contextmanager
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "Telegram-iOS"
PATCH = ROOT / "AyuGram.patch"
ORIGIN = "https://github.com/TelegramMessenger/Telegram-iOS.git"
COMMIT = "4334a025cfdfcbf10ed5d98d5f07914797e7c19f"
BASE_TREE = "6e716b5e232030beea5b516410098996d893691e"
PATCH_TREE = "3ce30c2e0e76f1aca22ded59441c904d24faf080"
PREVIEW_TREE = "4c78502cfb17e7c901e96f2a32d0c2d3d5f6d4fb"
STARTUP_TREE = "c222451503edf829b7079d753471c72146696517"
SIRI_TREE = "4befc1a372859c4da95dc6732b0d2ff5d2b9f1d5"
BRAND_TREE = "ca4166715ae927049f0e4c53a65327b19a781b15"
CUSTOM_TREE = "ca7dbef469a91bef4c9ae8b0419641c0a812aa6e"
FINAL_TREE = "92c801aa205ccb206a94d54ccbdce23d7be5fec0"
PATCH_HASH = "5527e50bdb720d108eeac23117838ce9942f522c43b8a6ba9d05fc53cf0e3c85"
NAMES = "Chibi2 Chibi Alt Desktop Discord Spotify Bard Nothing Extera Extera2 YaPlus Win95".split()
ICON_KEYS = ["AYGIcon"] + ["AYG" + name + "Icon" for name in NAMES]
SIZES = {"Icon@2x": 120, "Icon@3x": 180, "IconIpad": 76, "IconIpad@2x": 152,
         "IconLargeIpad@2x": 167, "NotificationIcon": 20, "NotificationIcon@2x": 40,
         "NotificationIcon@3x": 60}
EXTENSIONS = {"Share", "NotificationContent", "NotificationService", "Widget", "SiriIntents", "BroadcastUpload"}


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(*cmd, cwd=None, read=False):
    p = subprocess.run([str(x) for x in cmd], cwd=cwd or PROJECT, check=True,
                       stdout=subprocess.PIPE if read else None)
    if read:
        return p.stdout.decode("utf-8").strip()


def git(*args):
    return run("git", *args, read=True)


def update_chat_preview():
    # Keep compatibility with the first published AyuGram.patch.
    relative = "submodules/AyuGramUI/Sources/AYGChatPreviewItem.swift"
    target = PROJECT / relative
    reference = PROJECT / "submodules/SettingsUI/Sources/Themes/ThemeSettingsChatPreviewItem.swift"
    def preview_line(path):
        matches = [line for line in path.read_text().splitlines() if ".makeChatMessagePreviewItem(" in line]
        require(len(matches) == 1, "Неожиданный код предпросмотра в " + str(path))
        return matches[0]
    old = preview_line(target)
    fixed = old.replace("messages: [message]", "messages: [EngineMessage(message)]").replace(
        "isGiftMessageComposerPreview: false))",
        "isGiftMessageComposerPreview: false, activateGiftMessageInput: nil))")
    require(fixed == preview_line(reference), "Вызов предпросмотра не совпадает с Telegram 13.5")
    target.write_text(target.read_text().replace(old, fixed))
    run("git", "add", "--", relative)


# Source delta used only by the separate, local-storage diagnostic app.
BOOT_DELTA = r'''diff --git a/build-system/xtg_flavor.bzl b/build-system/xtg_flavor.bzl
index 1797c8081c03fd215ca5e30c093eb00a3adf52ce..7cc22cdab87f6e8bbb1c0b87e624905b3e2bf40b 100644
--- a/build-system/xtg_flavor.bzl
+++ b/build-system/xtg_flavor.bzl
@@ -21,7 +21,7 @@ xtg_flavor = _xtg_flavor
 
 # User-visible name of the app: what every "Telegram" that means *this app*
 # becomes, in Info.plist and in the renamed strings.
-xtg_brand_name = "AyuGram"
+xtg_brand_name = "AyuStart"
 
 # Name of the `.app` bundle and of its executable.
 xtg_brand_bundle_name = "ayugram"
diff --git a/submodules/PasscodeCore/Sources/Passcode.swift b/submodules/PasscodeCore/Sources/Passcode.swift
index 549dd26c85fcc635b69b303fdc2109b3f2f55f03..ab3cb9d9ded2fb6c44dfb2698e1c19af30b1c310 100644
--- a/submodules/PasscodeCore/Sources/Passcode.swift
+++ b/submodules/PasscodeCore/Sources/Passcode.swift
@@ -70,6 +70,11 @@ public final class PasscodeEnvironment: @unchecked Sendable {
     }
 
     public func sharedAccessGroup() throws -> String {
+        // The isolated app uses its own private Keychain group. Never retry
+        // a failed access in another namespace. Check before acquiring the lock.
+        if self.keychainScope == "ayustart-local-v1" && self.isMainApp {
+            return try self.privateAccessGroup()
+        }
         self.mutex.lock()
         defer { self.mutex.unlock() }
         guard let configuration = self.configuration else { throw PasscodeError.unavailable }
diff --git a/submodules/TelegramUI/Sources/AppDelegate.swift b/submodules/TelegramUI/Sources/AppDelegate.swift
index 1c528d54e58cbc4ebaaa315be821dd511fe82e1d..b64da715d7c67da8928d16c188170d413fae2ee8 100644
--- a/submodules/TelegramUI/Sources/AppDelegate.swift
+++ b/submodules/TelegramUI/Sources/AppDelegate.swift
@@ -230,6 +230,39 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
 
 @objc(AppDelegate) class AppDelegate: UIResponder, UIApplicationDelegate, PKPushRegistryDelegate, UNUserNotificationCenterDelegate, URLSessionDelegate, URLSessionTaskDelegate {
     @objc var window: UIWindow?
+
+    // Local diagnostic build. No account data, keys or file paths in the status.
+    private var aygLaunchLabel: UILabel?
+    private var aygLaunchStage = "S0"
+    private var aygLaunchDone = false
+
+    private func aygStage(_ stage: String, ready: Bool = false) {
+        guard !self.aygLaunchDone else { return }
+        self.aygLaunchStage = stage
+        NSLog("[AyuStart] %@", stage)
+        guard let host = self.window else { return }
+        let label = self.aygLaunchLabel ?? UILabel()
+        self.aygLaunchLabel = label
+        label.text = "AyuStart  ·  " + stage
+        label.font = UIFont.systemFont(ofSize: 14.0, weight: .semibold)
+        label.textColor = .white
+        label.textAlignment = .center
+        label.backgroundColor = stage.hasPrefix("E") ? UIColor.systemRed : UIColor.systemIndigo
+        label.layer.cornerRadius = 9
+        label.clipsToBounds = true
+        label.isUserInteractionEnabled = false
+        label.adjustsFontSizeToFitWidth = true
+        label.frame = CGRect(x: 12, y: max(64, host.safeAreaInsets.top + 6), width: max(160, host.bounds.width - 24), height: 38)
+        label.autoresizingMask = [.flexibleWidth]
+        if label.superview !== host { host.addSubview(label) }
+        host.bringSubviewToFront(label)
+        if ready {
+            self.aygLaunchDone = true
+            DispatchQueue.main.asyncAfter(deadline: .now() + 5.0) { [weak label] in
+                label?.removeFromSuperview()
+            }
+        }
+    }
     var nativeWindow: (UIWindow & WindowHost)?
     var mainWindow: Window1!
     private var statusBarHost: ApplicationStatusBarHost?
@@ -304,11 +337,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
             return existingSession
         }
         
-        let baseAppBundleId = Bundle.main.bundleIdentifier!
-        let appGroupName = "group.\(baseAppBundleId)"
-
         let configuration = URLSessionConfiguration.background(withIdentifier: identifier)
-        configuration.sharedContainerIdentifier = appGroupName
         configuration.isDiscretionary = false
         let session = URLSession(configuration: configuration, delegate: self, delegateQueue: .main)
         self.urlSessions.append(session)
@@ -441,6 +470,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
         }
         self.window = window
         self.nativeWindow = window
+        self.aygStage("S1 · Окно")
         
         hostView.containerView.layer.addSublayer(MetalEngine.shared.rootLayer)
         // On the first start after an update, compile the pipelines that would otherwise stall their first use.
@@ -561,11 +591,35 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
         
         let baseAppBundleId = Bundle.main.bundleIdentifier!
         let appGroupName = "group.\(baseAppBundleId)"
-        try! PasscodeEnvironment.shared.configure(PasscodeConfiguration(appGroupIdentifier: appGroupName, processRole: .mainApp, biometricKeychainService: walletBiometricKeychainService), privateAccessGroup: {
-            BuildConfig.keychainAccessGroup(baseAppBundleId: baseAppBundleId)
-        })
-        let maybeAppGroupUrl = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName)
-        
+        self.aygStage("S2 · Связка ключей")
+        guard baseAppBundleId.lowercased().contains("ayustart") else {
+            self.aygStage("E1 · Изменён ID тестового приложения")
+            return true
+        }
+        do {
+            try PasscodeEnvironment.shared.configure(PasscodeConfiguration(appGroupIdentifier: appGroupName, processRole: .mainApp, biometricKeychainService: walletBiometricKeychainService, keychainScope: "ayustart-local-v1"), privateAccessGroup: {
+                BuildConfig.keychainAccessGroup(baseAppBundleId: baseAppBundleId)
+            })
+            _ = try PasscodeEnvironment.shared.privateAccessGroup()
+        } catch {
+            self.aygStage("E2 · Нет доступа к связке ключей")
+            return true
+        }
+        self.aygStage("S3 · Локальные файлы")
+        let appGroupUrl: URL
+        do {
+            let support = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
+            appGroupUrl = support.appendingPathComponent("AyuStartLocal-v1", isDirectory: true)
+            var dataDirectory = appGroupUrl.appendingPathComponent("telegram-data", isDirectory: true)
+            try FileManager.default.createDirectory(at: dataDirectory, withIntermediateDirectories: true, attributes: nil)
+            var values = URLResourceValues()
+            values.isExcludedFromBackup = true
+            try dataDirectory.setResourceValues(values)
+        } catch {
+            self.aygStage("E3 · Ошибка локального хранилища")
+            return true
+        }
+
         let buildConfig = BuildConfig(baseAppBundleId: baseAppBundleId)
         self.buildConfig = buildConfig
         let signatureDict = BuildConfigExtra.signatureDict()
@@ -687,11 +741,6 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
             networkEngineFactory: RustNetworkEngineFactory()
         )
         
-        guard let appGroupUrl = maybeAppGroupUrl else {
-            self.mainWindow?.presentNative(UIAlertController(title: nil, message: "Error 2", preferredStyle: .alert))
-            return true
-        }
-        
         var isDebugConfiguration = false
         #if DEBUG
         isDebugConfiguration = true
@@ -717,10 +766,8 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
         } else {
             rootPath = rootPathForBasePath(appGroupUrl.path)
         }
-        if !isUITest {
-            performAppGroupUpgrades(appGroupPath: appGroupUrl.path, rootPath: rootPath)
-        }
         
+        self.aygStage("S4 · Инициализация базы")
         let deviceSpecificEncryptionParameters = BuildConfig.deviceSpecificEncryptionParameters(rootPath, baseAppBundleId: baseAppBundleId)
         let encryptionParameters = ValueBoxEncryptionParameters(forceEncryptionIfNoSet: false, key: ValueBoxEncryptionParameters.Key(data: deviceSpecificEncryptionParameters.key)!, salt: ValueBoxEncryptionParameters.Salt(data: deviceSpecificEncryptionParameters.salt)!)
         
@@ -751,6 +798,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
         }
         
         if !writeAbilityTestSuccess {
+            self.aygStage("E4 · Нет места или ошибка записи")
             let alertController = UIAlertController(title: nil, message: "The device does not have sufficient free space.", preferredStyle: .alert)
             alertController.addAction(UIAlertAction(title: "OK", style: .default, handler: { _ in
                 preconditionFailure()
@@ -1037,6 +1085,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
             }
         }, chatReadsHeld: self.chatReadHold.isHeld)
         
+        self.aygStage("S5 · Настройка аккаунтов")
         let accountManager: AccountManager<TelegramAccountManagerTypes> = setupAccountManager(basePath: rootPath + "/accounts-metadata", isTemporary: false, isReadOnly: false, useCaches: true, removeDatabaseOnError: true, resetLocalSecrets: {
             try resetWalletLocalSecrets()
         })
@@ -1100,12 +1149,14 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
             }
         }
         
+        self.aygStage("S6 · Загрузка настроек")
         let sharedContextSignal = currentPresentationDataAndSettings(accountManager: accountManager, systemUserInterfaceStyle: systemUserInterfaceStyle)
         |> map { initialPresentationDataAndSettings -> (AccountManager, InitialPresentationDataAndSettings) in
             return (accountManager, initialPresentationDataAndSettings)
         }
         |> deliverOnMainQueue
         |> mapToSignal { [self] accountManager, initialPresentationDataAndSettings -> Signal<(SharedApplicationContext, LoggingSettings), NoError> in
+            self.aygStage("S7 · Создание интерфейса")
             self.mainWindow?.hostView.containerView.backgroundColor =  initialPresentationDataAndSettings.presentationData.theme.chatList.backgroundColor
             
             let legacyBasePath = appGroupUrl.path
@@ -1307,7 +1358,12 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
             }
         }
         self.sharedContextPromise.set(sharedContextSignal
-        |> mapToSignal { sharedApplicationContext, loggingSettings -> Signal<SharedApplicationContext, NoError> in
+        |> mapToSignal { [weak self] sharedApplicationContext, loggingSettings -> Signal<SharedApplicationContext, NoError> in
+            DispatchQueue.main.async { [weak self] in
+                if self?.aygLaunchStage.hasPrefix("S7") == true {
+                    self?.aygStage("S8 · Выбор аккаунта")
+                }
+            }
             Logger.shared.logToFile = loggingSettings.logToFile
             Logger.shared.logToConsole = loggingSettings.logToConsole
             Logger.shared.redactSensitiveData = loggingSettings.redactSensitiveData
@@ -1496,6 +1552,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
 
                     self.mainWindow.debugAction = nil
                     self.mainWindow.viewController = context.rootController
+                    self.aygStage("OK · Список чатов", ready: true)
                     
                     #if DEBUG
                     if firstTime {
@@ -1572,6 +1629,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
             }
             self.authContextValue = context
             if let context = context {
+                self.aygStage("S9 · Ожидание экрана входа")
                 let presentationData = context.sharedContext.currentPresentationData.with({ $0 })
                 
                 let progressSignal = Signal<Never, NoError> { [weak self] subscriber in
@@ -1594,6 +1652,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
                 |> deliverOnMainQueue).start(next: { _ in
                     progressDisposable.dispose()
                     self.mainWindow.present(context.rootController, on: .root)
+                    self.aygStage("OK · Экран входа", ready: true)
                 }))
             } else {
                 authContextReadyDisposable.set(nil)
@@ -1891,6 +1950,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
 
         self.mainWindow?.updateDeviceMetrics()
         self.window?.makeKeyAndVisible()
+        self.aygStage(self.aygLaunchStage)
 
         for context in connectionOptions.urlContexts {
             let url = context.url
'''


SIRI_DELTA = r'''diff --git a/submodules/TelegramUI/Sources/AppDelegate.swift b/submodules/TelegramUI/Sources/AppDelegate.swift
index b64da715d7c67da8928d16c188170d413fae2ee8..fbd913a8e7ad26f8b6f42b93d4a0330b2048445a 100644
--- a/submodules/TelegramUI/Sources/AppDelegate.swift
+++ b/submodules/TelegramUI/Sources/AppDelegate.swift
@@ -1005,36 +1005,10 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
                 }
             })
         }, requestSiriAuthorization: { completion in
-            if #available(iOS 10, *) {
-                INPreferences.requestSiriAuthorization { status in
-                    if case .authorized = status {
-                        completion(true)
-                    } else {
-                        completion(false)
-                    }
-                }
-            } else {
-                completion(false)
-            }
+            // AyuStart uses a signing configuration without the Siri capability.
+            completion(false)
         }, siriAuthorization: {
-            if buildConfig.isSiriEnabled {
-                if #available(iOS 10, *) {
-                    switch INPreferences.siriAuthorizationStatus() {
-                    case .authorized:
-                        return .allowed
-                    case .denied, .restricted:
-                        return .denied
-                    case .notDetermined:
-                        return .notDetermined
-                    @unknown default:
-                        return .notDetermined
-                    }
-                } else {
-                    return .denied
-                }
-            } else {
-                return .denied
-            }
+            return .denied
         }, getWindowHost: {
             return self.nativeWindow
         }, presentNativeController: { controller in
'''


BRAND_DELTA = r'''diff --git a/build-system/xtg_flavor.bzl b/build-system/xtg_flavor.bzl
index 7cc22cdab87f6e8bbb1c0b87e624905b3e2bf40b..1797c8081c03fd215ca5e30c093eb00a3adf52ce 100644
--- a/build-system/xtg_flavor.bzl
+++ b/build-system/xtg_flavor.bzl
@@ -21,7 +21,7 @@ xtg_flavor = _xtg_flavor
 
 # User-visible name of the app: what every "Telegram" that means *this app*
 # becomes, in Info.plist and in the renamed strings.
-xtg_brand_name = "AyuStart"
+xtg_brand_name = "AyuGram"
 
 # Name of the `.app` bundle and of its executable.
 xtg_brand_bundle_name = "ayugram"
diff --git a/submodules/TelegramUI/Sources/AppDelegate.swift b/submodules/TelegramUI/Sources/AppDelegate.swift
index fbd913a8e7ad26f8b6f42b93d4a0330b2048445a..1697ec4461d48c2bd5cd43bbea526cd289e82bcc 100644
--- a/submodules/TelegramUI/Sources/AppDelegate.swift
+++ b/submodules/TelegramUI/Sources/AppDelegate.swift
@@ -239,15 +239,17 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
     private func aygStage(_ stage: String, ready: Bool = false) {
         guard !self.aygLaunchDone else { return }
         self.aygLaunchStage = stage
-        NSLog("[AyuStart] %@", stage)
+        NSLog("[AyuGram] %@", stage)
+        if ready { self.aygLaunchDone = true }
+        guard stage.hasPrefix("E") else { return }
         guard let host = self.window else { return }
         let label = self.aygLaunchLabel ?? UILabel()
         self.aygLaunchLabel = label
-        label.text = "AyuStart  ·  " + stage
+        label.text = "AyuGram  ·  " + stage
         label.font = UIFont.systemFont(ofSize: 14.0, weight: .semibold)
         label.textColor = .white
         label.textAlignment = .center
-        label.backgroundColor = stage.hasPrefix("E") ? UIColor.systemRed : UIColor.systemIndigo
+        label.backgroundColor = UIColor.systemRed
         label.layer.cornerRadius = 9
         label.clipsToBounds = true
         label.isUserInteractionEnabled = false
@@ -256,12 +258,6 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
         label.autoresizingMask = [.flexibleWidth]
         if label.superview !== host { host.addSubview(label) }
         host.bringSubviewToFront(label)
-        if ready {
-            self.aygLaunchDone = true
-            DispatchQueue.main.asyncAfter(deadline: .now() + 5.0) { [weak label] in
-                label?.removeFromSuperview()
-            }
-        }
     }
     var nativeWindow: (UIWindow & WindowHost)?
     var mainWindow: Window1!
@@ -1005,7 +1001,7 @@ private func extractAccountManagerState(records: AccountRecordsView<TelegramAcco
                 }
             })
         }, requestSiriAuthorization: { completion in
-            // AyuStart uses a signing configuration without the Siri capability.
+            // AyuGram uses a signing configuration without the Siri capability.
             completion(false)
         }, siriAuthorization: {
             return .denied
'''


CUSTOM_DELTA = r'''diff --git a/Telegram/Telegram-iOS/AYGLocales/en.json b/Telegram/Telegram-iOS/AYGLocales/en.json
index 2885b0da4e30de79d8c14c007a63b6d727fc1356..ee540a3924a3c619cd9d1bdc24b5a760f2361a96 100644
--- a/Telegram/Telegram-iOS/AYGLocales/en.json
+++ b/Telegram/Telegram-iOS/AYGLocales/en.json
@@ -1,4 +1,10 @@
 {
+  "AYGBroom": "Broom",
+  "AYGSnow": "Falling snow in chats",
+  "AYGPersonalColors": "Personal colors",
+  "AYGSaturation": "Saturation",
+  "AYGSaturationExample": "First Last",
+  "AYGSaturationInfo": "Set saturation to 0% to disable personal colors.",
   "AYGAccountBackupReminder": "Make sure you have a backup access method. Keep a SIM for SMS or an additional session logged in to avoid being locked out.",
   "AYGCustomizationPreviewText": "do they really have to keep changing the UI every update..?",
   "AYGDeletedMessagesCleared": "Saved deleted messages cleared.",
diff --git a/Telegram/Telegram-iOS/AYGLocales/ru.json b/Telegram/Telegram-iOS/AYGLocales/ru.json
index 44e7ced0d03afd7491769ce2565383c75b798f2e..646bef19915d2e7e267f5c217312211e3d4fde7f 100644
--- a/Telegram/Telegram-iOS/AYGLocales/ru.json
+++ b/Telegram/Telegram-iOS/AYGLocales/ru.json
@@ -1,4 +1,10 @@
 {
+  "AYGBroom": "Метла",
+  "AYGSnow": "Падающий снег в чатах",
+  "AYGPersonalColors": "Персональные цвета",
+  "AYGSaturation": "Насыщенность",
+  "AYGSaturationExample": "Имя Фамилия",
+  "AYGSaturationInfo": "Установите насыщенность на 0%, чтобы отключить персональные цвета",
   "AYGAccountBackupReminder": "Убедитесь, что у вас есть запасной вариант входа: активная SIM-карта или дополнительная сессия, чтобы не потерять доступ к аккаунту.",
   "AYGCustomizationPreviewText": "им что, обязательно менять интерфейс каждое обновление..?",
   "AYGDeletedMessagesCleared": "Сохранённые удалённые сообщения очищены.",
diff --git a/Telegram/Telegram-iOS/AYGLocales/uk.json b/Telegram/Telegram-iOS/AYGLocales/uk.json
index d17f4858b5629c7b8c4c0dfc529a14e0f3f5bdfd..d2e31bdc05284b65338f0529e2fc24d2a506fb26 100644
--- a/Telegram/Telegram-iOS/AYGLocales/uk.json
+++ b/Telegram/Telegram-iOS/AYGLocales/uk.json
@@ -1 +1,7 @@
-{"AboutText1":"Клієнт Telegram з забороненим функціоналом був створений на основі {api_link}.","AppIconHeader":"Іконка додатку","AttachmentsFolderMaxSizeDescription":"Якщо розмір папки перевищує цей ліміт, найстаріші вкладення будуть видалені з пристрою.","AttachmentsFolderMaxSizeHeader":"Максимальний розмір папки","AyuAttachments":"Тека вкладень AyuGram","AyuDatabase":"База даних AyuGram","AyuForwardStatusChunkCount":"частина %1$d з %2$d","AyuForwardStatusFinished":"Готово","AyuForwardStatusForwarding":"Пересилання повідомлень","AyuForwardStatusLoadingMedia":"Завантаження медіа","AyuForwardStatusPreparing":"Переслані повідомлення","AyuForwardStatusSentCount":"відправлено %1$d з %2$d","AyuPreferences":"Налаштування AyuGram","BoxActionReset":"Скинути","CaseInsensitiveExpression":"Без врахування регістру","CategoriesHeader":"Категорії","CategoryAppearance":"Вигляд","CategoryChats":"Чати","CategoryCustomization":"Персоналізація","CategoryFilters":"Фільтри","CategoryGeneral":"Загальне","CategoryGhostMode":"Режим привида","CategoryOther":"Інше","CategorySpy":"Шпигун","ChannelBottomButton":"Нижня кнопка в каналах","ChannelBottomButtonDiscuss":"Обговорення","ChannelBottomButtonHide":"Сховати","ChannelBottomButtonMute":"Вимкнути сповіщення","ChatFoldersHeader":"Папки","ClearDeletedMenuText":"Очистити видалені","ClearDeletedMessagesActionText":"Очистити","ClearDeletedMessagesText":"Ви дійсно хочете очистити всі видалені повідомлення в цьому чаті?","ClearDeletedMessagesTitle":"Очистити видалені повідомлення","CollapseSimilarChannels":"Згортати подібні канали","ConfirmationGIF":"Ви дійсно хочете надіслати цю GIF?","ConfirmationSticker":"Ви дійсно хочете надіслати цю наліпку?","ConfirmationVoice":"Ви дійсно хочете надіслати це голосове повідомлення?","ConfirmationsTitle":"Підтвердження","ContentsReadDateMenuText":"Дата прочитання вмісту","ContextCopyCallbackData":"Копіювати callback-дані","ContextCopyID":"Скопіювати ID","ContextHideMessage":"Сховати","ContextMenuElementsHeader":"Елементи контекстного меню","CopyUsernameAsLink":"Копіювати ім'я користувача як посилання","CrashReporting":"Звітування про збої","CrashReportingDescription":"Коли цей параметр увімкнено, після збою програми вам буде запропоновано надіслати звіт. Ви можете вирішити, чи надіслати його, чи ні.","CustomizationHeader":"Персоналізація","CustomizeFontTitle":"Налаштувати шрифт","DeleteDateMenuText":"Дата видалення","DeleteKeepLocally":"Зберігати локально","DeleteOwnMessages":"Видалити свої повідомлення","DeleteOwnMessagesConfirmation":"Ви впевнені, що хочете видалити всі ваші повідомлення з цієї групи?","DeletedMarkCross":"Хрест","DeletedMarkEyeCrossed":"Перекреслене око","DeletedMarkNothing":"Нічого","DeletedMarkText":"Позначка «видалено»","DeletedMarkTrashBin":"Кошик","DeveloperPopup":"**{item}** є членом команди розробників **exteraGram**.","DisableAds":"Вимкнути рекламу","DisableColorfulCover":"Вимкнути адаптивний колір","DisableCustomBackgrounds":"Вимкнути користувацькі фони","DisableGhostMode":"Вимкнути режим привида","DisableGhostModeTray":"Вимкнути режим привида","DisableNotificationsDelay":"Вимкнути затримку сповіщень","DisableSimilarChannels":"Вимкнути подібні канали","DisableStories":"Вимкнути історії","DisableStreamerModeTray":"Вимкнути режим стрімера","DisplayGhostStatus":"Статус режиму привида в списку діалогів","DocsText":"Документація","DonateInfoV0":"Пригостіть нас кавою або допоможіть продовжувати роботу нашого сервера для оновлень. Якщо вам потрібен значок, подивіться вище - ми поки що не видаємо їх.","DonateInfoV1":"Пригостіть нас кавою або допоможіть продовжувати роботу нашого сервера для оновлень.","DonateInfoV2":"Пригостіть нас кавою або допоможіть продовжувати роботу нашого сервера для оновлень. Напишіть до **%1$s** після **пожертвування**.","DontReadMessages":"Не читати повідомлення","DontReadStories":"Не читати історії","DontSendOnlinePackets":"Не надсилати «в мережі»","DontSendUploadProgress":"Не надсилати «друкую»","DrawerElementsHeader":"Елементи меню","EditedMarkText":"Позначка «змінено»","EditsHistoryMenuText":"Історія","EditsHistoryTitle":"Історія редагувань","EnableColorfulCover":"Увімкнути адаптивний колір","EnableExpression":"Увімкнути фільтр","EnableGhostMode":"Увімкнути режим привида","EnableGhostModeStories":"Увімкнути режим привида","EnableGhostModeTray":"Увімкнути режим привида","EnableStreamerModeTray":"Увімкнути режим стрімера","ExclusionAlwaysRead":"Завжди читати","ExclusionAlwaysType":"Завжди друкувати","ExclusionDontRead":"Ніколи не читати","ExclusionDontType":"Ніколи не друкувати","ExclusionTitle":"Виберіть вид виключення","ExclusionUseDefault":"За замовчуванням","ExpireMediaContextMenuText":"Спалити","ExpiringVideoMessageNote":"Це відеоповідомлення можна відтворити безліч разів.","ExpiringVoiceMessageNote":"Це голосове повідомлення можна відтворити безліч разів.","ExportDataCancel":"Ні, закрити вікно","ExportDataConfirm":"Так, експортувати","ExportDataDescription":"Вона буде експортована в теку зі збереженими вкладеннями.","ExportDataFailure":"Не вдалося експортувати базу даних.","ExportDataSuccess":"Базу даних успішно експортовано.","ExportDataTitle":"Експортувати базу даних AyuGram?","ExportDatabaseButton":"Експорт бази даних","ExteraChatsAlert":"Не ставте запитання, пов’язані з **AyuGram** у **exteraGram** чатах. Якщо вам потрібна допомога, запитайте в офіційному **AyuGram** чаті.","FiltersClearPopupActionText":"Очистити","FiltersClearPopupAltActionText":"Очистити невідомі","FiltersClearPopupText":"Ви впевнені, що бажаєте видалити всі фільтри?","FiltersClearPopupTitle":"Очистити фільтри","FiltersExportClipboard":"Копіювати до буфера обміну","FiltersExportTitle":"Оберіть спосіб імпорту фільтрів","FiltersExportURL":"Опублікувати на dpaste.com","FiltersHideFromBlocked":"Сховати від заблокованих користувачів","FiltersHideFromBlockedNote":"Увімкнено фільтри повідомлень.","FiltersImportAction":"Імпорт","FiltersImportClipboard":"Вставити з буфера обміну","FiltersImportTitle":"Оберіть спосіб імпорту фільтрів","FiltersImportURL":"Імпорт з URL-адреси","FiltersMenuClear":"Очистити","FiltersMenuExport":"Експорт","FiltersMenuImport":"Імпорт","FiltersMenuSelectChat":"Обрати чат","FiltersQuickShadowBan":"Тіньовий бан","FiltersQuickUnshadowBan":"Зняти тіньовий бан","FiltersShadowBan":"Тіньовий бан","FiltersSheetDialogsToResolve_few":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_many":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_one":"**%1$d** відсутній діалог","FiltersSheetDialogsToResolve_other":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_two":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_zero":"**%1$d** діалогів буде запрошено","FiltersSheetNewExclusions_few":"**%1$d** нових винятків","FiltersSheetNewExclusions_many":"**%1$d** нових винятків","FiltersSheetNewExclusions_one":"**%1$d** новий виняток","FiltersSheetNewExclusions_other":"**%1$d** нових винятків","FiltersSheetNewExclusions_two":"**%1$d** нових винятків","FiltersSheetNewExclusions_zero":"**%1$d** нових винятків","FiltersSheetNewFilters_few":"**%1$d** нових фільтрів","FiltersSheetNewFilters_many":"**%1$d** нових фільтрів","FiltersSheetNewFilters_one":"**%1$d** новий фільтр","FiltersSheetNewFilters_other":"**%1$d** нових фільтрів","FiltersSheetNewFilters_two":"**%1$d** нових фільтрів","FiltersSheetNewFilters_zero":"**%1$d** нових фільтрів","FiltersSheetRemovedExclusions_few":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_many":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_one":"**%1$d** прибраний виняток","FiltersSheetRemovedExclusions_other":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_two":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_zero":"**%1$d** видалених винятків","FiltersSheetRemovedFilters_few":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_many":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_one":"**%1$d** видалений фільтр","FiltersSheetRemovedFilters_other":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_two":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_zero":"**%1$d** видалених фільтрів","FiltersSheetTitle":"Застосувати зміни фільтрів?","FiltersSheetUpdatedFilters_few":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_many":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_one":"**%1$d** оновлений фільтр","FiltersSheetUpdatedFilters_other":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_two":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_zero":"**%1$d** оновлених фільтрів","FiltersToastFailFetch":"Не вдалося отримати фільтри.","FiltersToastFailImport":"Не вдалось імпортувати фільтри.","FiltersToastFailNoChanges":"Фільтри такі самі, як поточні.","FiltersToastFailPublish":"Не вдалося опублікувати фільтри.","FiltersToastSuccess":"Фільтри успішно імпортовано.","FirstLaunchAlert":"AyuGram - **безплатний** клієнт і повинен бути отриманий тільки з наших **офіційних джерел**. Ви приймаєте **повну відповідальність** за використання цього додатку зі своїм акаунтом.","FontDefault":"За замовчуванням","GIFConfirmation":"Для GIF","GhostEssentialsHeader":"Режим привида","GhostModeDisabled":"Режим привида вимкнено","GhostModeEnabled":"Режим привида ввімкнено","GhostModeGlobalSettings":"Глобальні налаштування","GhostModeGlobalSettingsDescription":"Однакове для всіх акаунтів","GhostModeIsActive":"Режим привида ввімкнено","GhostModeOptionLongTapDescription":"Утримуйте будь-який параметр, щоб зафіксувати його значення переключаючи режим привида.","GhostModeShortcut":"Увійти з режимом привида","GhostModeSwitchedToGlobalSettings":"Увімкнено однакові налаштування для всіх акаунтів.","GhostModeSwitchedToIndividualSettings":"Увімкнені індивідуальні налаштування для кожного акаунту.","GhostModeToggle":"Режим привида","HideChannelReactions":"Приховати реакції у каналах","HideFilteredMessagesMenuText":"Сховати відфільтровані","HideGroupReactions":"Приховати реакції у групах","HideNextViewsDescriptionAyu":"Приховувати мої перегляди назавжди, доки не буде вимкнено режим привида.","HideNotificationBadge":"Приховати значок сповіщення","HideNotificationBadgeDescription":"Приховує лічильник сповіщень на значку програми на панелі завдань і в системному треї.","HideNotificationCounters":"Приховати лічильник повідомлень","HideSimilarChannelsTab":"Сховати теку подібних каналів","IDCopiedToast":"ID скопійовано до буфера обміну.","IconAlternative":"AyuGram Alt","IconAyuTyan":"AyuTyan","IconBard":"Google Bard","IconDefault":"За замовчуванням","IconDiscord":"Discord","IconExtera":"extera","IconNothing":"Nothing","IconSpotify":"Spotify","IconYaPlus":"Yandex Plus","ImportDataCancel":"Ні, закрити вікно","ImportDataConfirm":"Так, замінити наявну","ImportDataDescription":"Це замінить поточну базу даних.","ImportDataFailure":"Не вдалося імпортувати базу даних.","ImportDataNotFound":"Немає бази даних для імпорту.","ImportDataSuccess":"Базу даних успішно імпортовано.","ImportDataTitle":"Імпортувати базу даних AyuGram?","ImportDatabaseButton":"Імпорт бази даних","ImproveLinkPreviews":"Покращити перегляд посилань","IntroAbout":"Вітаю в AyuGram Desktop.\nЗробіть свій власний Telegram.","InvalidConnectionLayerNote":"Під час оновлення сталася помилка. Будь ласка, увійдіть ще раз.","JumpToBeginning":"На початок","KeepAliveService":"Push-сервіс AyuGram","KeepAliveServiceNote":"Ми рекомендуємо перейти на **FCM** версію.","KillApp":"Закрити додаток","LReadMessages":"Прочитати все локально","LastSeenPillAutoRefresh":"Auto-Refresh","LikelyOfflineStatus":"оффлайн ?","LinksChannel":"Канал","LinksChats":"Чати","LinksDocumentation":"Документація","LinksHeader":"Посилання","LinksTranslate":"Переклад","LocalPremium":"Локальний Telegram Premium","LocalPremiumAlert":"З локальним Telegram Premium ви не матимете збільшених лімітів і не зможете надсилати анімовані емодзі. Інші користувачі не бачитимуть ваш преміум емодзі та колір цитат.","LocalPremiumNotice":"Ви використовуєте **локальний** Telegram Premium.\nВам доступний обмежений перекладач та деякі **локальні** фічі Telegram Premium.","MainFont":"Шрифт програми","MarkReadAfterAction":"Читати при взаємодіях","MarkReadAfterActionDescription":"Автоматично читає повідомлення при надсиланні нового або при реакції на нього.","MarkReadAfterPoll":"При голосуванні","MarkReadAfterReaction":"При реакції","MarkReadAfterSend":"При відправленні","MaterialSwitches":"Перемикачі в стилі MD3","MaximumMediaSizeCellular":"Ліміт розміру медіа (мобільні дані)","MaximumMediaSizeWiFi":"Ліміт розміру медіа (Wi-Fi)","MessageDetailsBitratePC":"Бітрейт","MessageDetailsDatacenterPC":"Дата-центр","MessageDetailsDatePC":"Дата","MessageDetailsEditedDatePC":"Дата редагування","MessageDetailsFileNamePC":"Ім'я файлу","MessageDetailsFilePathPC":"Шлях до файлу","MessageDetailsFileSizePC":"Розмір файлу","MessageDetailsForwardedDatePC":"Дата пересилання","MessageDetailsMimeTypePC":"Тип медіа","MessageDetailsPC":"Деталі","MessageDetailsPackOwnerFetchingPC":"отримання...","MessageDetailsPackOwnerNotFoundPC":"не знайдено","MessageDetailsPackOwnerPC":"Власник наліпок","MessageDetailsResolutionPC":"Роздільність","MessageDetailsSharesPC":"Поширень","MessageDetailsViewsPC":"Переглядів","MessageFieldElementAttach":"Вкладення","MessageFieldElementCommands":"Команди","MessageFieldElementEmoji":"Емодзі","MessageFieldElementTTL":"TTL","MessageFieldElementVoice":"Запис голосового повідомлення","MessageFieldElementsHeader":"Елементи поля повідомлень","MessageFieldPopupsHeader":"Спливні вікна поля повідомлення","MessageSavingOtherHeader":"Інше","MessageSavingSaveForBots":"Зберігати діалоги з ботами","MessageSavingSaveMedia":"Зберегти вкладення","MessageSavingSaveMediaHint":"Налаштувати чати та ліміти","MessageSavingSaveMediaHintPopup":"Переконайтеся, що ліміти налаштовані під ваші потреби.","MessageSavingSaveMediaInPrivateChannels":"Приватні канали","MessageSavingSaveMediaInPrivateChats":"Приватні чати","MessageSavingSaveMediaInPrivateGroups":"Приватні групи","MessageSavingSaveMediaInPublicChannels":"Публічні канали","MessageSavingSaveMediaInPublicGroups":"Публічні групи","MessageSavingSavePath":"Тека для вкладень","MessageSavingSavePathTitle":"Оберіть теку","MessageShotCopy":"Копіювати","MessageShotPreferences":"Параметри","MessageShotPreview":"Попередній перегляд","MessageShotSave":"Зберегти","MessageShotShowBackground":"Показувати фон","MessageShotShowColorfulReplies":"Показувати кольорові відповіді","MessageShotShowDate":"Показувати дату","MessageShotShowReactions":"Показувати реакції","MessageShotTheme":"Тема","MessageShotThemeApply":"Застосувати","MessageShotThemeDefault":"За замовчуванням","MessageShotThemeSelectTitle":"Виберіть тему повідомлення","MessageShotTopBarText":"Знімок","MonospaceFont":"Моноширинний шрифт","OfficialResourcePopup":"**{item}** є офіційним ресурсом **exteraGram** або **AyuGram**.","OncePhotoMessageNote":"Це фото можна дивитися нескінченно.","OnceVideoMessageNote":"Це відео можна дивитися нескінченно.","OnePlayTTL":"одне програвання","OneViewTTL":"один перегляд","PeekOnlineMenuText":"Піддивитися «онлайн»","PeekOnlineSuccess":"Підглянуто через","PushNotificationCount":"Повідомлень отримано через FCM","QoLTogglesHeader":"Корисні функції","QuickAdminShortcuts":"Швидкі адмін-дії","ReadConfirmationBoxActionText":"Прочитати","ReadConfirmationBoxQuestion":"Ви хочете прочитати всі повідомлення?","ReadDateMenuText":"Дата прочитання","ReadExclusionMenuText":"Виключення нечиталки","ReadUntilMenuText":"Прочитати","RegexFilterBulletinAction":"До поточного чату","RegexFilterBulletinText":"Фільтр доданий до **спільних фільтрів**.","RegexFilterQuickAdd":"Додати фільтр","RegexFilters":"Фільтри повідомлень","RegexFiltersAdd":"Додати фільтр","RegexFiltersAddAction":"Відкрити regex101","RegexFiltersAddDescription":"Ви можете використати <![CDATA[<a href=\"https://regex101.com/r/3XHb17\">regex101.com</a>]]> для тестування та налагодження регулярного виразу.","RegexFiltersAddError":"Синтаксична помилка регулярного виразу","RegexFiltersAmount_few":"%1$d фільтрів","RegexFiltersAmount_many":"%1$d фільтрів","RegexFiltersAmount_one":"%1$d фільтр","RegexFiltersAmount_other":"%1$d фільтрів","RegexFiltersAmount_two":"%1$d фільтра","RegexFiltersAmount_zero":"%1$d фільтрів","RegexFiltersEdit":"Редагувати фільтр","RegexFiltersEnable":"Увімкнути фільтри","RegexFiltersEnableSharedInChats":"Увімкнути загальні фільтри у чатах","RegexFiltersExcluded":"Винятки фільтрів","RegexFiltersExcludedAmount_few":"%1$d виключено","RegexFiltersExcludedAmount_many":"%1$d виключено","RegexFiltersExcludedAmount_one":"%1$d виключено","RegexFiltersExcludedAmount_other":"%1$d виключено","RegexFiltersExcludedAmount_two":"%1$d виключено","RegexFiltersExcludedAmount_zero":"%1$d виключено","RegexFiltersHeader":"Фільтри","RegexFiltersListEmpty":"Тут ще немає фільтрів.","RegexFiltersPlaceholder":"Вираз","RegexFiltersShared":"Загальні фільтри","RegisterURLScheme":"Асоціювати посилання з AyuGram","RepeatMessage":"Повторити повідомлення","ReplaceMarksWithIcons":"Замінити значками","ReversedExpression":"Перевернутий","SReadMessages":"Прочитати все на сервері","SaveDeletedMessages":"Зберігати видаленні повідомлення","SaveMessagesHistory":"Зберігати історію редагувань","SearchByIDResults":"Знайдено за ID","SecretMessageNekogram":"Вибачте, але це не Nekogram.","SecretMessageTecno":"Телефони Tecno найкращі.","SecretMessageXiaomiFailure":"Встановіть кастомну прошивку.","SecretMessageXiaomiSuccess":"Ви використовуєте гарний телефон.","SecretMessageXiaomiWarning":"Купуйте Pixel, не возіться з Xiaomi.","SemiTransparentDeletedMessages":"Напівпрозорі видалені повідомлення","SendAsSticker":"Надіслати як наліпку","SendOfflinePacketAfterOnline":"Автоматичний «офлайн»","SendWithSound":"Надіслати зі звуком","SendWithoutSoundByDefault":"Надсилати без звуку","SendWithoutSoundByDefaultAlways":"Завжди","SendWithoutSoundByDefaultDescription":"Надсилає вихідні повідомлення без звуку за замовчуванням.","SendWithoutSoundByDefaultInGhostMode":"У режимі привида","SendWithoutSoundByDefaultNever":"Ніколи","SessionTerminated":"Сесію **%1$s** було припинено. Ви все ще можете переглядати кешовані повідомлення.","SettingsBiggerWindow":"Збільшене вікно","SettingsContextMenuDescription":"Розширене меню з'являться, якщо утримувати клавіші CTRL або SHIFT і клацнути правою кнопкою миші на повідомленні.","SettingsContextMenuItemExtended":"Розширене меню","SettingsContextMenuItemHidden":"Приховувати","SettingsContextMenuItemShown":"Показувати","SettingsContextMenuReactionsPanel":"Панель реакцій","SettingsContextMenuTitle":"Виберіть, коли показувати пункт","SettingsContextMenuViewsPanel":"Панель переглядів","SettingsCustomizationHint":"Необхідно перезапустити додаток після внесення змін до розділу \"Персоналізація\".","SettingsDescription":"Просто клієнт на основі exteraGram з функціями, які порушують ToS.","SettingsIncreaseWebviewHeight":"Збільшити висоту контенту","SettingsIncreaseWebviewWidth":"Збільшити ширину контенту","SettingsRecentStickersCount":"Кількість останніх наліпок","SettingsShowID":"Показати ID діалогу","SettingsShowID_Hide":"Сховати","SettingsShowMessageSeconds":"Показувати секунди повідомлень","SettingsShowMessageShot":"Показати спливаюче вікно","SettingsShowMessageShotDescription":"Дозволяє робити знімок обраних повідомлень.","SettingsSpoofWebviewAsAndroid":"Імітувати Android","SettingsWatermark":"AyuGram розроблений і підтримується Radolyn Labs.","SettingsWideMultiplier":"Розмір повідомлень (мультиплікатор)","SettingsWideMultiplierDescription":"Ви можете змінити ширину повідомлень для зручнішого відображення на широких моніторах.","ShowFilteredMessagesMenuText":"Показати відфільтровані","ShowOnlyAddedEmojisAndStickers":"Показувати лише додані наліпки та смайлики","SimpleQuotesAndReplies":"Вимкнути кольорові відповіді","SmoothScroll":"Плавна прокрутка","SpyEssentialsHeader":"Налаштування шпигуна","SpySaveLocalOnline":"Зберегти останній онлайн","SpySaveLocalOnlineDescription":"Зберігає останній відомий онлайн для людей із прихованим останнім відвідуванням. Ви зможете **дуже приблизно** побачити, коли вони були востаннє онлайн.","SpySaveReadMarks":"Зберігати дату прочитання","SpySaveReadMarksDescription":"Локально зберігає дані про прочитані повідомлення. Це буде показано, якщо Telegram не надасть дату прочитання.","StickerConfirmation":"Для наліпок","StreamerModeToggle":"Режим стрімера","SuggestGhostModeBeforeViewingStory":"Пропонувати привида для історій","SuggestGhostModeBeforeViewingStoryDescription":"Показує сповіщення перед відкриттям історій, пропонуючи увімкнути режим привида.","SuggestGhostModeStoryActionTextNo":"Ні","SuggestGhostModeStoryActionTextYes":"Так","SuggestGhostModeStoryText":"Увімкнути режим привида перед переглядом історії?","SuggestGhostModeTitle":"Режим привида","SupportDescription1":"Підтримати розробку","SupportDescription2":"{item} і отримай унікальний значок!","SupportHeader":"Підтримка","SupporterPopup":"**{item}** підтримав розробку **exteraGram** або **AyuGram** і отримав ексклюзивний значок.","TelegramCacheDatabase":"База даних Telegram","TrayElementsHeader":"Склад лотка","TypingExclusionMenuText":"Виключення недрукувалки","UnforwardableContextMenuText":"Просте пересилання заборонено.","UpdateAyuGram":"Оновити AyuGram","UploadSpeedBoostPC":"Прискорення завантаження","UseScheduledMessages":"Планувати повідомлення","UseScheduledMessagesDescription":"Автоматично відкладає вихідні повідомлення, які відправлятимуться через ~12 секунд (довше для медіа). Використовуючи цю функцію ви не з'являєтесь в онлайн.\nУникайте використання в ненадійних мережах.","UserMessagesMenuText":"Повідомлення користувача","UserNotFoundMessage":"Користувача не знайдено.","UtilityRestartRequired":"Додаток закриється через 5 секунд.","ViewDeletedMenuText":"Переглянути видалені","ViewFiltersMenuText":"Переглянути фільтри","VoiceConfirmation":"Для голосових повідомлень","WALMode":"Увімкнути режим WAL"}
\ No newline at end of file
+{
+  "AYGBroom": "Мітла",
+  "AYGSnow": "Сніг у чатах",
+  "AYGPersonalColors": "Персональні кольори",
+  "AYGSaturation": "Насиченість",
+  "AYGSaturationExample": "Ім’я Прізвище",
+  "AYGSaturationInfo": "Встановіть насиченість на 0%, щоб вимкнути персональні кольори.","AboutText1":"Клієнт Telegram з забороненим функціоналом був створений на основі {api_link}.","AppIconHeader":"Іконка додатку","AttachmentsFolderMaxSizeDescription":"Якщо розмір папки перевищує цей ліміт, найстаріші вкладення будуть видалені з пристрою.","AttachmentsFolderMaxSizeHeader":"Максимальний розмір папки","AyuAttachments":"Тека вкладень AyuGram","AyuDatabase":"База даних AyuGram","AyuForwardStatusChunkCount":"частина %1$d з %2$d","AyuForwardStatusFinished":"Готово","AyuForwardStatusForwarding":"Пересилання повідомлень","AyuForwardStatusLoadingMedia":"Завантаження медіа","AyuForwardStatusPreparing":"Переслані повідомлення","AyuForwardStatusSentCount":"відправлено %1$d з %2$d","AyuPreferences":"Налаштування AyuGram","BoxActionReset":"Скинути","CaseInsensitiveExpression":"Без врахування регістру","CategoriesHeader":"Категорії","CategoryAppearance":"Вигляд","CategoryChats":"Чати","CategoryCustomization":"Персоналізація","CategoryFilters":"Фільтри","CategoryGeneral":"Загальне","CategoryGhostMode":"Режим привида","CategoryOther":"Інше","CategorySpy":"Шпигун","ChannelBottomButton":"Нижня кнопка в каналах","ChannelBottomButtonDiscuss":"Обговорення","ChannelBottomButtonHide":"Сховати","ChannelBottomButtonMute":"Вимкнути сповіщення","ChatFoldersHeader":"Папки","ClearDeletedMenuText":"Очистити видалені","ClearDeletedMessagesActionText":"Очистити","ClearDeletedMessagesText":"Ви дійсно хочете очистити всі видалені повідомлення в цьому чаті?","ClearDeletedMessagesTitle":"Очистити видалені повідомлення","CollapseSimilarChannels":"Згортати подібні канали","ConfirmationGIF":"Ви дійсно хочете надіслати цю GIF?","ConfirmationSticker":"Ви дійсно хочете надіслати цю наліпку?","ConfirmationVoice":"Ви дійсно хочете надіслати це голосове повідомлення?","ConfirmationsTitle":"Підтвердження","ContentsReadDateMenuText":"Дата прочитання вмісту","ContextCopyCallbackData":"Копіювати callback-дані","ContextCopyID":"Скопіювати ID","ContextHideMessage":"Сховати","ContextMenuElementsHeader":"Елементи контекстного меню","CopyUsernameAsLink":"Копіювати ім'я користувача як посилання","CrashReporting":"Звітування про збої","CrashReportingDescription":"Коли цей параметр увімкнено, після збою програми вам буде запропоновано надіслати звіт. Ви можете вирішити, чи надіслати його, чи ні.","CustomizationHeader":"Персоналізація","CustomizeFontTitle":"Налаштувати шрифт","DeleteDateMenuText":"Дата видалення","DeleteKeepLocally":"Зберігати локально","DeleteOwnMessages":"Видалити свої повідомлення","DeleteOwnMessagesConfirmation":"Ви впевнені, що хочете видалити всі ваші повідомлення з цієї групи?","DeletedMarkCross":"Хрест","DeletedMarkEyeCrossed":"Перекреслене око","DeletedMarkNothing":"Нічого","DeletedMarkText":"Позначка «видалено»","DeletedMarkTrashBin":"Кошик","DeveloperPopup":"**{item}** є членом команди розробників **exteraGram**.","DisableAds":"Вимкнути рекламу","DisableColorfulCover":"Вимкнути адаптивний колір","DisableCustomBackgrounds":"Вимкнути користувацькі фони","DisableGhostMode":"Вимкнути режим привида","DisableGhostModeTray":"Вимкнути режим привида","DisableNotificationsDelay":"Вимкнути затримку сповіщень","DisableSimilarChannels":"Вимкнути подібні канали","DisableStories":"Вимкнути історії","DisableStreamerModeTray":"Вимкнути режим стрімера","DisplayGhostStatus":"Статус режиму привида в списку діалогів","DocsText":"Документація","DonateInfoV0":"Пригостіть нас кавою або допоможіть продовжувати роботу нашого сервера для оновлень. Якщо вам потрібен значок, подивіться вище - ми поки що не видаємо їх.","DonateInfoV1":"Пригостіть нас кавою або допоможіть продовжувати роботу нашого сервера для оновлень.","DonateInfoV2":"Пригостіть нас кавою або допоможіть продовжувати роботу нашого сервера для оновлень. Напишіть до **%1$s** після **пожертвування**.","DontReadMessages":"Не читати повідомлення","DontReadStories":"Не читати історії","DontSendOnlinePackets":"Не надсилати «в мережі»","DontSendUploadProgress":"Не надсилати «друкую»","DrawerElementsHeader":"Елементи меню","EditedMarkText":"Позначка «змінено»","EditsHistoryMenuText":"Історія","EditsHistoryTitle":"Історія редагувань","EnableColorfulCover":"Увімкнути адаптивний колір","EnableExpression":"Увімкнути фільтр","EnableGhostMode":"Увімкнути режим привида","EnableGhostModeStories":"Увімкнути режим привида","EnableGhostModeTray":"Увімкнути режим привида","EnableStreamerModeTray":"Увімкнути режим стрімера","ExclusionAlwaysRead":"Завжди читати","ExclusionAlwaysType":"Завжди друкувати","ExclusionDontRead":"Ніколи не читати","ExclusionDontType":"Ніколи не друкувати","ExclusionTitle":"Виберіть вид виключення","ExclusionUseDefault":"За замовчуванням","ExpireMediaContextMenuText":"Спалити","ExpiringVideoMessageNote":"Це відеоповідомлення можна відтворити безліч разів.","ExpiringVoiceMessageNote":"Це голосове повідомлення можна відтворити безліч разів.","ExportDataCancel":"Ні, закрити вікно","ExportDataConfirm":"Так, експортувати","ExportDataDescription":"Вона буде експортована в теку зі збереженими вкладеннями.","ExportDataFailure":"Не вдалося експортувати базу даних.","ExportDataSuccess":"Базу даних успішно експортовано.","ExportDataTitle":"Експортувати базу даних AyuGram?","ExportDatabaseButton":"Експорт бази даних","ExteraChatsAlert":"Не ставте запитання, пов’язані з **AyuGram** у **exteraGram** чатах. Якщо вам потрібна допомога, запитайте в офіційному **AyuGram** чаті.","FiltersClearPopupActionText":"Очистити","FiltersClearPopupAltActionText":"Очистити невідомі","FiltersClearPopupText":"Ви впевнені, що бажаєте видалити всі фільтри?","FiltersClearPopupTitle":"Очистити фільтри","FiltersExportClipboard":"Копіювати до буфера обміну","FiltersExportTitle":"Оберіть спосіб імпорту фільтрів","FiltersExportURL":"Опублікувати на dpaste.com","FiltersHideFromBlocked":"Сховати від заблокованих користувачів","FiltersHideFromBlockedNote":"Увімкнено фільтри повідомлень.","FiltersImportAction":"Імпорт","FiltersImportClipboard":"Вставити з буфера обміну","FiltersImportTitle":"Оберіть спосіб імпорту фільтрів","FiltersImportURL":"Імпорт з URL-адреси","FiltersMenuClear":"Очистити","FiltersMenuExport":"Експорт","FiltersMenuImport":"Імпорт","FiltersMenuSelectChat":"Обрати чат","FiltersQuickShadowBan":"Тіньовий бан","FiltersQuickUnshadowBan":"Зняти тіньовий бан","FiltersShadowBan":"Тіньовий бан","FiltersSheetDialogsToResolve_few":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_many":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_one":"**%1$d** відсутній діалог","FiltersSheetDialogsToResolve_other":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_two":"**%1$d** діалогів буде запрошено","FiltersSheetDialogsToResolve_zero":"**%1$d** діалогів буде запрошено","FiltersSheetNewExclusions_few":"**%1$d** нових винятків","FiltersSheetNewExclusions_many":"**%1$d** нових винятків","FiltersSheetNewExclusions_one":"**%1$d** новий виняток","FiltersSheetNewExclusions_other":"**%1$d** нових винятків","FiltersSheetNewExclusions_two":"**%1$d** нових винятків","FiltersSheetNewExclusions_zero":"**%1$d** нових винятків","FiltersSheetNewFilters_few":"**%1$d** нових фільтрів","FiltersSheetNewFilters_many":"**%1$d** нових фільтрів","FiltersSheetNewFilters_one":"**%1$d** новий фільтр","FiltersSheetNewFilters_other":"**%1$d** нових фільтрів","FiltersSheetNewFilters_two":"**%1$d** нових фільтрів","FiltersSheetNewFilters_zero":"**%1$d** нових фільтрів","FiltersSheetRemovedExclusions_few":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_many":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_one":"**%1$d** прибраний виняток","FiltersSheetRemovedExclusions_other":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_two":"**%1$d** видалених винятків","FiltersSheetRemovedExclusions_zero":"**%1$d** видалених винятків","FiltersSheetRemovedFilters_few":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_many":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_one":"**%1$d** видалений фільтр","FiltersSheetRemovedFilters_other":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_two":"**%1$d** видалених фільтрів","FiltersSheetRemovedFilters_zero":"**%1$d** видалених фільтрів","FiltersSheetTitle":"Застосувати зміни фільтрів?","FiltersSheetUpdatedFilters_few":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_many":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_one":"**%1$d** оновлений фільтр","FiltersSheetUpdatedFilters_other":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_two":"**%1$d** оновлених фільтрів","FiltersSheetUpdatedFilters_zero":"**%1$d** оновлених фільтрів","FiltersToastFailFetch":"Не вдалося отримати фільтри.","FiltersToastFailImport":"Не вдалось імпортувати фільтри.","FiltersToastFailNoChanges":"Фільтри такі самі, як поточні.","FiltersToastFailPublish":"Не вдалося опублікувати фільтри.","FiltersToastSuccess":"Фільтри успішно імпортовано.","FirstLaunchAlert":"AyuGram - **безплатний** клієнт і повинен бути отриманий тільки з наших **офіційних джерел**. Ви приймаєте **повну відповідальність** за використання цього додатку зі своїм акаунтом.","FontDefault":"За замовчуванням","GIFConfirmation":"Для GIF","GhostEssentialsHeader":"Режим привида","GhostModeDisabled":"Режим привида вимкнено","GhostModeEnabled":"Режим привида ввімкнено","GhostModeGlobalSettings":"Глобальні налаштування","GhostModeGlobalSettingsDescription":"Однакове для всіх акаунтів","GhostModeIsActive":"Режим привида ввімкнено","GhostModeOptionLongTapDescription":"Утримуйте будь-який параметр, щоб зафіксувати його значення переключаючи режим привида.","GhostModeShortcut":"Увійти з режимом привида","GhostModeSwitchedToGlobalSettings":"Увімкнено однакові налаштування для всіх акаунтів.","GhostModeSwitchedToIndividualSettings":"Увімкнені індивідуальні налаштування для кожного акаунту.","GhostModeToggle":"Режим привида","HideChannelReactions":"Приховати реакції у каналах","HideFilteredMessagesMenuText":"Сховати відфільтровані","HideGroupReactions":"Приховати реакції у групах","HideNextViewsDescriptionAyu":"Приховувати мої перегляди назавжди, доки не буде вимкнено режим привида.","HideNotificationBadge":"Приховати значок сповіщення","HideNotificationBadgeDescription":"Приховує лічильник сповіщень на значку програми на панелі завдань і в системному треї.","HideNotificationCounters":"Приховати лічильник повідомлень","HideSimilarChannelsTab":"Сховати теку подібних каналів","IDCopiedToast":"ID скопійовано до буфера обміну.","IconAlternative":"AyuGram Alt","IconAyuTyan":"AyuTyan","IconBard":"Google Bard","IconDefault":"За замовчуванням","IconDiscord":"Discord","IconExtera":"extera","IconNothing":"Nothing","IconSpotify":"Spotify","IconYaPlus":"Yandex Plus","ImportDataCancel":"Ні, закрити вікно","ImportDataConfirm":"Так, замінити наявну","ImportDataDescription":"Це замінить поточну базу даних.","ImportDataFailure":"Не вдалося імпортувати базу даних.","ImportDataNotFound":"Немає бази даних для імпорту.","ImportDataSuccess":"Базу даних успішно імпортовано.","ImportDataTitle":"Імпортувати базу даних AyuGram?","ImportDatabaseButton":"Імпорт бази даних","ImproveLinkPreviews":"Покращити перегляд посилань","IntroAbout":"Вітаю в AyuGram Desktop.\nЗробіть свій власний Telegram.","InvalidConnectionLayerNote":"Під час оновлення сталася помилка. Будь ласка, увійдіть ще раз.","JumpToBeginning":"На початок","KeepAliveService":"Push-сервіс AyuGram","KeepAliveServiceNote":"Ми рекомендуємо перейти на **FCM** версію.","KillApp":"Закрити додаток","LReadMessages":"Прочитати все локально","LastSeenPillAutoRefresh":"Auto-Refresh","LikelyOfflineStatus":"оффлайн ?","LinksChannel":"Канал","LinksChats":"Чати","LinksDocumentation":"Документація","LinksHeader":"Посилання","LinksTranslate":"Переклад","LocalPremium":"Локальний Telegram Premium","LocalPremiumAlert":"З локальним Telegram Premium ви не матимете збільшених лімітів і не зможете надсилати анімовані емодзі. Інші користувачі не бачитимуть ваш преміум емодзі та колір цитат.","LocalPremiumNotice":"Ви використовуєте **локальний** Telegram Premium.\nВам доступний обмежений перекладач та деякі **локальні** фічі Telegram Premium.","MainFont":"Шрифт програми","MarkReadAfterAction":"Читати при взаємодіях","MarkReadAfterActionDescription":"Автоматично читає повідомлення при надсиланні нового або при реакції на нього.","MarkReadAfterPoll":"При голосуванні","MarkReadAfterReaction":"При реакції","MarkReadAfterSend":"При відправленні","MaterialSwitches":"Перемикачі в стилі MD3","MaximumMediaSizeCellular":"Ліміт розміру медіа (мобільні дані)","MaximumMediaSizeWiFi":"Ліміт розміру медіа (Wi-Fi)","MessageDetailsBitratePC":"Бітрейт","MessageDetailsDatacenterPC":"Дата-центр","MessageDetailsDatePC":"Дата","MessageDetailsEditedDatePC":"Дата редагування","MessageDetailsFileNamePC":"Ім'я файлу","MessageDetailsFilePathPC":"Шлях до файлу","MessageDetailsFileSizePC":"Розмір файлу","MessageDetailsForwardedDatePC":"Дата пересилання","MessageDetailsMimeTypePC":"Тип медіа","MessageDetailsPC":"Деталі","MessageDetailsPackOwnerFetchingPC":"отримання...","MessageDetailsPackOwnerNotFoundPC":"не знайдено","MessageDetailsPackOwnerPC":"Власник наліпок","MessageDetailsResolutionPC":"Роздільність","MessageDetailsSharesPC":"Поширень","MessageDetailsViewsPC":"Переглядів","MessageFieldElementAttach":"Вкладення","MessageFieldElementCommands":"Команди","MessageFieldElementEmoji":"Емодзі","MessageFieldElementTTL":"TTL","MessageFieldElementVoice":"Запис голосового повідомлення","MessageFieldElementsHeader":"Елементи поля повідомлень","MessageFieldPopupsHeader":"Спливні вікна поля повідомлення","MessageSavingOtherHeader":"Інше","MessageSavingSaveForBots":"Зберігати діалоги з ботами","MessageSavingSaveMedia":"Зберегти вкладення","MessageSavingSaveMediaHint":"Налаштувати чати та ліміти","MessageSavingSaveMediaHintPopup":"Переконайтеся, що ліміти налаштовані під ваші потреби.","MessageSavingSaveMediaInPrivateChannels":"Приватні канали","MessageSavingSaveMediaInPrivateChats":"Приватні чати","MessageSavingSaveMediaInPrivateGroups":"Приватні групи","MessageSavingSaveMediaInPublicChannels":"Публічні канали","MessageSavingSaveMediaInPublicGroups":"Публічні групи","MessageSavingSavePath":"Тека для вкладень","MessageSavingSavePathTitle":"Оберіть теку","MessageShotCopy":"Копіювати","MessageShotPreferences":"Параметри","MessageShotPreview":"Попередній перегляд","MessageShotSave":"Зберегти","MessageShotShowBackground":"Показувати фон","MessageShotShowColorfulReplies":"Показувати кольорові відповіді","MessageShotShowDate":"Показувати дату","MessageShotShowReactions":"Показувати реакції","MessageShotTheme":"Тема","MessageShotThemeApply":"Застосувати","MessageShotThemeDefault":"За замовчуванням","MessageShotThemeSelectTitle":"Виберіть тему повідомлення","MessageShotTopBarText":"Знімок","MonospaceFont":"Моноширинний шрифт","OfficialResourcePopup":"**{item}** є офіційним ресурсом **exteraGram** або **AyuGram**.","OncePhotoMessageNote":"Це фото можна дивитися нескінченно.","OnceVideoMessageNote":"Це відео можна дивитися нескінченно.","OnePlayTTL":"одне програвання","OneViewTTL":"один перегляд","PeekOnlineMenuText":"Піддивитися «онлайн»","PeekOnlineSuccess":"Підглянуто через","PushNotificationCount":"Повідомлень отримано через FCM","QoLTogglesHeader":"Корисні функції","QuickAdminShortcuts":"Швидкі адмін-дії","ReadConfirmationBoxActionText":"Прочитати","ReadConfirmationBoxQuestion":"Ви хочете прочитати всі повідомлення?","ReadDateMenuText":"Дата прочитання","ReadExclusionMenuText":"Виключення нечиталки","ReadUntilMenuText":"Прочитати","RegexFilterBulletinAction":"До поточного чату","RegexFilterBulletinText":"Фільтр доданий до **спільних фільтрів**.","RegexFilterQuickAdd":"Додати фільтр","RegexFilters":"Фільтри повідомлень","RegexFiltersAdd":"Додати фільтр","RegexFiltersAddAction":"Відкрити regex101","RegexFiltersAddDescription":"Ви можете використати <![CDATA[<a href=\"https://regex101.com/r/3XHb17\">regex101.com</a>]]> для тестування та налагодження регулярного виразу.","RegexFiltersAddError":"Синтаксична помилка регулярного виразу","RegexFiltersAmount_few":"%1$d фільтрів","RegexFiltersAmount_many":"%1$d фільтрів","RegexFiltersAmount_one":"%1$d фільтр","RegexFiltersAmount_other":"%1$d фільтрів","RegexFiltersAmount_two":"%1$d фільтра","RegexFiltersAmount_zero":"%1$d фільтрів","RegexFiltersEdit":"Редагувати фільтр","RegexFiltersEnable":"Увімкнути фільтри","RegexFiltersEnableSharedInChats":"Увімкнути загальні фільтри у чатах","RegexFiltersExcluded":"Винятки фільтрів","RegexFiltersExcludedAmount_few":"%1$d виключено","RegexFiltersExcludedAmount_many":"%1$d виключено","RegexFiltersExcludedAmount_one":"%1$d виключено","RegexFiltersExcludedAmount_other":"%1$d виключено","RegexFiltersExcludedAmount_two":"%1$d виключено","RegexFiltersExcludedAmount_zero":"%1$d виключено","RegexFiltersHeader":"Фільтри","RegexFiltersListEmpty":"Тут ще немає фільтрів.","RegexFiltersPlaceholder":"Вираз","RegexFiltersShared":"Загальні фільтри","RegisterURLScheme":"Асоціювати посилання з AyuGram","RepeatMessage":"Повторити повідомлення","ReplaceMarksWithIcons":"Замінити значками","ReversedExpression":"Перевернутий","SReadMessages":"Прочитати все на сервері","SaveDeletedMessages":"Зберігати видаленні повідомлення","SaveMessagesHistory":"Зберігати історію редагувань","SearchByIDResults":"Знайдено за ID","SecretMessageNekogram":"Вибачте, але це не Nekogram.","SecretMessageTecno":"Телефони Tecno найкращі.","SecretMessageXiaomiFailure":"Встановіть кастомну прошивку.","SecretMessageXiaomiSuccess":"Ви використовуєте гарний телефон.","SecretMessageXiaomiWarning":"Купуйте Pixel, не возіться з Xiaomi.","SemiTransparentDeletedMessages":"Напівпрозорі видалені повідомлення","SendAsSticker":"Надіслати як наліпку","SendOfflinePacketAfterOnline":"Автоматичний «офлайн»","SendWithSound":"Надіслати зі звуком","SendWithoutSoundByDefault":"Надсилати без звуку","SendWithoutSoundByDefaultAlways":"Завжди","SendWithoutSoundByDefaultDescription":"Надсилає вихідні повідомлення без звуку за замовчуванням.","SendWithoutSoundByDefaultInGhostMode":"У режимі привида","SendWithoutSoundByDefaultNever":"Ніколи","SessionTerminated":"Сесію **%1$s** було припинено. Ви все ще можете переглядати кешовані повідомлення.","SettingsBiggerWindow":"Збільшене вікно","SettingsContextMenuDescription":"Розширене меню з'являться, якщо утримувати клавіші CTRL або SHIFT і клацнути правою кнопкою миші на повідомленні.","SettingsContextMenuItemExtended":"Розширене меню","SettingsContextMenuItemHidden":"Приховувати","SettingsContextMenuItemShown":"Показувати","SettingsContextMenuReactionsPanel":"Панель реакцій","SettingsContextMenuTitle":"Виберіть, коли показувати пункт","SettingsContextMenuViewsPanel":"Панель переглядів","SettingsCustomizationHint":"Необхідно перезапустити додаток після внесення змін до розділу \"Персоналізація\".","SettingsDescription":"Просто клієнт на основі exteraGram з функціями, які порушують ToS.","SettingsIncreaseWebviewHeight":"Збільшити висоту контенту","SettingsIncreaseWebviewWidth":"Збільшити ширину контенту","SettingsRecentStickersCount":"Кількість останніх наліпок","SettingsShowID":"Показати ID діалогу","SettingsShowID_Hide":"Сховати","SettingsShowMessageSeconds":"Показувати секунди повідомлень","SettingsShowMessageShot":"Показати спливаюче вікно","SettingsShowMessageShotDescription":"Дозволяє робити знімок обраних повідомлень.","SettingsSpoofWebviewAsAndroid":"Імітувати Android","SettingsWatermark":"AyuGram розроблений і підтримується Radolyn Labs.","SettingsWideMultiplier":"Розмір повідомлень (мультиплікатор)","SettingsWideMultiplierDescription":"Ви можете змінити ширину повідомлень для зручнішого відображення на широких моніторах.","ShowFilteredMessagesMenuText":"Показати відфільтровані","ShowOnlyAddedEmojisAndStickers":"Показувати лише додані наліпки та смайлики","SimpleQuotesAndReplies":"Вимкнути кольорові відповіді","SmoothScroll":"Плавна прокрутка","SpyEssentialsHeader":"Налаштування шпигуна","SpySaveLocalOnline":"Зберегти останній онлайн","SpySaveLocalOnlineDescription":"Зберігає останній відомий онлайн для людей із прихованим останнім відвідуванням. Ви зможете **дуже приблизно** побачити, коли вони були востаннє онлайн.","SpySaveReadMarks":"Зберігати дату прочитання","SpySaveReadMarksDescription":"Локально зберігає дані про прочитані повідомлення. Це буде показано, якщо Telegram не надасть дату прочитання.","StickerConfirmation":"Для наліпок","StreamerModeToggle":"Режим стрімера","SuggestGhostModeBeforeViewingStory":"Пропонувати привида для історій","SuggestGhostModeBeforeViewingStoryDescription":"Показує сповіщення перед відкриттям історій, пропонуючи увімкнути режим привида.","SuggestGhostModeStoryActionTextNo":"Ні","SuggestGhostModeStoryActionTextYes":"Так","SuggestGhostModeStoryText":"Увімкнути режим привида перед переглядом історії?","SuggestGhostModeTitle":"Режим привида","SupportDescription1":"Підтримати розробку","SupportDescription2":"{item} і отримай унікальний значок!","SupportHeader":"Підтримка","SupporterPopup":"**{item}** підтримав розробку **exteraGram** або **AyuGram** і отримав ексклюзивний значок.","TelegramCacheDatabase":"База даних Telegram","TrayElementsHeader":"Склад лотка","TypingExclusionMenuText":"Виключення недрукувалки","UnforwardableContextMenuText":"Просте пересилання заборонено.","UpdateAyuGram":"Оновити AyuGram","UploadSpeedBoostPC":"Прискорення завантаження","UseScheduledMessages":"Планувати повідомлення","UseScheduledMessagesDescription":"Автоматично відкладає вихідні повідомлення, які відправлятимуться через ~12 секунд (довше для медіа). Використовуючи цю функцію ви не з'являєтесь в онлайн.\nУникайте використання в ненадійних мережах.","UserMessagesMenuText":"Повідомлення користувача","UserNotFoundMessage":"Користувача не знайдено.","UtilityRestartRequired":"Додаток закриється через 5 секунд.","ViewDeletedMenuText":"Переглянути видалені","ViewFiltersMenuText":"Переглянути фільтри","VoiceConfirmation":"Для голосових повідомлень","WALMode":"Увімкнути режим WAL"}
\ No newline at end of file
diff --git a/submodules/AccountContext/Sources/PeerNameColors.swift b/submodules/AccountContext/Sources/PeerNameColors.swift
index 63c13124ff5b90417c394653b97cf0b605e27b44..0786458b3496e3d7e716f46243822cbe36453b5a 100644
--- a/submodules/AccountContext/Sources/PeerNameColors.swift
+++ b/submodules/AccountContext/Sources/PeerNameColors.swift
@@ -33,6 +33,20 @@ public class PeerNameColors: Equatable {
         public let secondary: UIColor?
         public let tertiary: UIColor?
         
+        public func aygChatColors(dark: Bool) -> Colors {
+            let percent = AYGCustomizationManager.shared.settings.personalColorSaturation
+            guard percent < 100 else {
+                return self
+            }
+            func adjusted(_ color: UIColor) -> UIColor {
+                return PeerNameColors.aygAdjustedColor(color, dark: dark, percent: percent)
+            }
+            if percent == 0 {
+                return Colors(main: adjusted(self.main))
+            }
+            return Colors(main: adjusted(self.main), secondary: self.secondary.map(adjusted), tertiary: self.tertiary.map(adjusted))
+        }
+
         public init(main: UIColor, secondary: UIColor?, tertiary: UIColor?) {
             self.main = main
             self.secondary = secondary
@@ -63,6 +77,23 @@ public class PeerNameColors: Equatable {
         }
     }
     
+    // Local chat presentation only. Leave the stored peer, picker and profile palette intact.
+    public static func aygAdjustedColor(_ color: UIColor, dark: Bool, percent: Int) -> UIColor {
+        guard percent < 100 else {
+            return color
+        }
+        let neutral: CGFloat = dark ? 1.0 : 0.08
+        var hue: CGFloat = 0.0
+        var saturation: CGFloat = 0.0
+        var brightness: CGFloat = 0.0
+        var alpha: CGFloat = 1.0
+        guard color.getHue(&hue, saturation: &saturation, brightness: &brightness, alpha: &alpha) else {
+            return color
+        }
+        let fraction = CGFloat(max(0, percent)) / 100.0
+        return UIColor(hue: hue, saturation: saturation * fraction, brightness: neutral + (brightness - neutral) * fraction, alpha: alpha)
+    }
+
     public static var defaultSingleColors: [Int32: Colors] {
         return [
             0: Colors(main: UIColor(rgb: 0xcc5049)),
diff --git a/submodules/AyuGramUI/Sources/AYGChatPreviewItem.swift b/submodules/AyuGramUI/Sources/AYGChatPreviewItem.swift
index 8c3f9bb56b3e685516d75587f95f2fd33f81f863..9a3832c095df0c03c7378daf10a14b39b337bfae 100644
--- a/submodules/AyuGramUI/Sources/AYGChatPreviewItem.swift
+++ b/submodules/AyuGramUI/Sources/AYGChatPreviewItem.swift
@@ -237,7 +237,7 @@ final class AYGChatPreviewItemNode: ListViewItemNode {
 
             var markImage: UIImage?
             if let image = item.deletedMark {
-                markImage = generateTintedImage(image: image, color: item.deletedMarkColor)
+                markImage = image.renderingMode == .alwaysOriginal ? image : generateTintedImage(image: image, color: item.deletedMarkColor)
             }
 
             // Mirrors `chatMessageItemLayoutConstants`: the text bubble's side inset
diff --git a/submodules/AyuGramUI/Sources/AYGCustomizationController.swift b/submodules/AyuGramUI/Sources/AYGCustomizationController.swift
index 0541a6b13479397008382a4307efb6578495f2ff..b98f8ded560390217b0ac5f0eca8874a3da0f262 100644
--- a/submodules/AyuGramUI/Sources/AYGCustomizationController.swift
+++ b/submodules/AyuGramUI/Sources/AYGCustomizationController.swift
@@ -11,8 +11,7 @@ import PresentationDataUtils
 import AccountContext
 import MergeLists
 
-// AYG: Customization. A one-for-one port of AyuGram for Android's
-// `CustomizationPreferencesActivity.fillItems` — same rows, same order, same copy.
+// AYG: Customization, including the iOS chat appearance controls.
 //
 // Every row on this screen writes through `AYGCustomizationManager` (TelegramCore),
 // which persists to the App Group defaults under `AYG.customization.`. What reads it:
@@ -44,7 +43,8 @@ private var aygDeletedMarkTitles: [String] {
         aygString("DeletedMarkNothing"),
         aygString("DeletedMarkTrashBin"),
         aygString("DeletedMarkCross"),
-        aygString("DeletedMarkEyeCrossed")
+        aygString("DeletedMarkEyeCrossed"),
+        "🧹 " + aygString("AYGBroom")
     ]
 }
 
@@ -81,6 +81,7 @@ private struct AYGCustomizationItemTag: ItemListItemTag {
 private enum AYGCustomizationSection: Int32 {
     case customization
     case usefulFeatures
+    case personalColors
 }
 
 // AYG: the picker's swatches. Index 0 is not in `AyuMessageUtils.deletedColors` —
@@ -102,6 +103,8 @@ private final class AYGCustomizationArguments {
     let toggleLocalPremium: (Bool) -> Void
     let toggleDisableAds: (Bool) -> Void
     let toggleDisplayGhostStatus: (Bool) -> Void
+    let toggleSnow: (Bool) -> Void
+    let setSaturation: (Int) -> Void
 
     init(
         context: AccountContext,
@@ -110,7 +113,9 @@ private final class AYGCustomizationArguments {
         selectDeletedMarkColor: @escaping (Int) -> Void,
         toggleLocalPremium: @escaping (Bool) -> Void,
         toggleDisableAds: @escaping (Bool) -> Void,
-        toggleDisplayGhostStatus: @escaping (Bool) -> Void
+        toggleDisplayGhostStatus: @escaping (Bool) -> Void,
+        toggleSnow: @escaping (Bool) -> Void,
+        setSaturation: @escaping (Int) -> Void
     ) {
         self.context = context
         self.toggleSemiTransparent = toggleSemiTransparent
@@ -119,6 +124,8 @@ private final class AYGCustomizationArguments {
         self.toggleLocalPremium = toggleLocalPremium
         self.toggleDisableAds = toggleDisableAds
         self.toggleDisplayGhostStatus = toggleDisplayGhostStatus
+        self.toggleSnow = toggleSnow
+        self.setSaturation = setSaturation
     }
 }
 
@@ -134,12 +141,18 @@ private enum AYGCustomizationEntry: ItemListNodeEntry {
     case localPremium(Bool)
     case disableAds(Bool)
     case displayGhostStatus(Bool)
+    case snow(Bool)
+    case colorsHeader(String)
+    case saturation(Int, String, String)
+    case colorsInfo(String)
 
     var section: ItemListSectionId {
         switch self {
         case .customizationHeader, .messagesPreview, .semiTransparent, .deletedMark, .deletedMarkColor:
             return AYGCustomizationSection.customization.rawValue
-        case .usefulHeader, .localPremium, .disableAds, .displayGhostStatus:
+        case .colorsHeader, .saturation, .colorsInfo:
+            return AYGCustomizationSection.personalColors.rawValue
+        case .usefulHeader, .localPremium, .disableAds, .displayGhostStatus, .snow:
             return AYGCustomizationSection.usefulFeatures.rawValue
         }
     }
@@ -155,6 +168,10 @@ private enum AYGCustomizationEntry: ItemListNodeEntry {
         case .localPremium: return 9
         case .disableAds: return 10
         case .displayGhostStatus: return 11
+        case .snow: return 12
+        case .colorsHeader: return 13
+        case .saturation: return 14
+        case .colorsInfo: return 15
         }
     }
 
@@ -165,14 +182,16 @@ private enum AYGCustomizationEntry: ItemListNodeEntry {
     func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
         let arguments = arguments as! AYGCustomizationArguments
         switch self {
-        case let .customizationHeader(text), let .usefulHeader(text):
+        case let .customizationHeader(text), let .usefulHeader(text), let .colorsHeader(text):
             return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
         case let .messagesPreview(wallpaper, chatFontSize, chatBubbleCorners, timestamp, translucent, mark, colorIndex):
             // Android's `DeletedMessagesCell`: one incoming bubble on the current
             // wallpaper, stamped an hour ago, flagged deleted — so the switch, the
             // mark and the mark's colour can all be watched taking effect.
             var markImage: UIImage?
-            if let iconName = mark.inlineImageName {
+            if mark == .broom {
+                markImage = AYGMarkArtwork.broom
+            } else if let iconName = mark.inlineImageName {
                 markImage = UIImage(bundleImageName: iconName)
             }
             return AYGChatPreviewItem(
@@ -194,7 +213,7 @@ private enum AYGCustomizationEntry: ItemListNodeEntry {
                 deletedMarkOffsetX: CGFloat(mark.inlineOffsetX)
             )
         case let .semiTransparent(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("SemiTransparentDeletedMessages"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("SemiTransparentDeletedMessages"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSemiTransparent(value)
             })
         case let .deletedMark(mark):
@@ -208,7 +227,7 @@ private enum AYGCustomizationEntry: ItemListNodeEntry {
             if let iconName = mark.previewImageName, let icon = UIImage(bundleImageName: iconName) {
                 labelStyle = .textWithIcon(icon)
             }
-            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, title: aygString("DeletedMarkText"), label: "", labelStyle: labelStyle, sectionId: self.section, style: .blocks, disclosureStyle: .none, action: {
+            return ItemListDisclosureItem(presentationData: presentationData, systemStyle: .glass, title: aygString("DeletedMarkText"), label: mark == .broom ? "🧹" : "", labelStyle: labelStyle, sectionId: self.section, style: .blocks, disclosureStyle: .none, action: {
                 arguments.openDeletedMark()
             })
         case let .deletedMarkColor(index):
@@ -218,15 +237,22 @@ private enum AYGCustomizationEntry: ItemListNodeEntry {
             })
         case let .localPremium(value):
             // Tagged so the ripple can be anchored on this row's node.
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("LocalPremium"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("LocalPremium"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleLocalPremium(value)
             }, tag: AYGCustomizationItemTag(value: AYGCustomizationEntry.localPremium(false).stableId))
         case let .disableAds(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("DisableAds"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("DisableAds"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleDisableAds(value)
             })
+        case let .snow(value):
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("AYGSnow"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: arguments.toggleSnow)
+        case let .saturation(percent, title, example):
+            let color = arguments.context.peerNameColors.get(.blue, dark: presentationData.theme.overallDarkAppearance).main
+            return AYGSaturationItem(presentationData: presentationData, percent: percent, title: title, example: example, color: color, sectionId: self.section, changed: arguments.setSaturation)
+        case let .colorsInfo(text):
+            return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
         case let .displayGhostStatus(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("DisplayGhostStatus"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("DisplayGhostStatus"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleDisplayGhostStatus(value)
             })
         }
@@ -241,14 +267,18 @@ private func aygCustomizationEntries(presentationData: PresentationData, preview
         .semiTransparent(state.semiTransparentDeletedMessages),
         .deletedMark(state.deletedMark)
     ]
-    // The colour grid only exists while a mark is actually drawn.
-    if state.deletedMark != .none {
+    // System emoji keep their original colors. Preserve the last palette choice for template marks.
+    if state.deletedMark != .none && state.deletedMark != .broom {
         entries.append(.deletedMarkColor(state.deletedMarkColor))
     }
     entries.append(.usefulHeader(aygString("QoLTogglesHeader").uppercased()))
     entries.append(.localPremium(state.localPremium))
     entries.append(.disableAds(state.disableAds))
     entries.append(.displayGhostStatus(state.displayGhostStatus))
+    entries.append(.snow(state.snowEnabled))
+    entries.append(.colorsHeader(aygString("AYGPersonalColors").uppercased()))
+    entries.append(.saturation(state.personalColorSaturation, aygString("AYGSaturation").uppercased(), aygString("AYGSaturationExample")))
+    entries.append(.colorsInfo(aygString("AYGSaturationInfo")))
     return entries
 }
 
@@ -350,6 +380,10 @@ public func aygCustomizationController(context: AccountContext) -> ViewControlle
         updateState { state in
             state.displayGhostStatus = value
         }
+    }, toggleSnow: { value in
+        updateState { $0.snowEnabled = value }
+    }, setSaturation: { percent in
+        updateState { $0.personalColorSaturation = percent }
     })
 
     let signal = combineLatest(queue: .mainQueue(),
diff --git a/submodules/AyuGramUI/Sources/AYGExpandableSwitchItem.swift b/submodules/AyuGramUI/Sources/AYGExpandableSwitchItem.swift
index 49bf9f10bd318acffd4a36411c1f96f1d62001a0..2bdfcf1632ddc7eea088c245a4eecb2b6132b931 100644
--- a/submodules/AyuGramUI/Sources/AYGExpandableSwitchItem.swift
+++ b/submodules/AyuGramUI/Sources/AYGExpandableSwitchItem.swift
@@ -101,7 +101,7 @@ public class AYGExpandableSwitchItem: ListViewItem, ItemListItem {
 
     public let selectable: Bool = true
 
-    public init(presentationData: ItemListPresentationData, systemStyle: ItemListSystemStyle = .legacy, icon: UIImage? = nil, title: String, value: Bool, isExpanded: Bool, subItems: [SubItem], type: AYGExpandableSwitchItemNodeType = .regular, enableInteractiveChanges: Bool = true, enabled: Bool = true, displayLocked: Bool = false, disableLeadingInset: Bool = false, maximumNumberOfLines: Int = 1, noCorners: Bool = false, sectionId: ItemListSectionId, style: ItemListStyle, updated: @escaping (Bool) -> Void, activatedWhileDisabled: @escaping () -> Void = {}, selectAction: @escaping () -> Void, subAction: @escaping (SubItem) -> Void, subLongPressAction: ((SubItem) -> Void)? = nil, tag: ItemListItemTag? = nil) {
+    public init(presentationData: ItemListPresentationData, systemStyle: ItemListSystemStyle = .legacy, icon: UIImage? = nil, title: String, value: Bool, isExpanded: Bool, subItems: [SubItem], type: AYGExpandableSwitchItemNodeType = .regular, enableInteractiveChanges: Bool = true, enabled: Bool = true, displayLocked: Bool = false, disableLeadingInset: Bool = false, maximumNumberOfLines: Int = 0, noCorners: Bool = false, sectionId: ItemListSectionId, style: ItemListStyle, updated: @escaping (Bool) -> Void, activatedWhileDisabled: @escaping () -> Void = {}, selectAction: @escaping () -> Void, subAction: @escaping (SubItem) -> Void, subLongPressAction: ((SubItem) -> Void)? = nil, tag: ItemListItemTag? = nil) {
         self.presentationData = presentationData
         self.systemStyle = systemStyle
         self.icon = icon
@@ -418,11 +418,13 @@ public class AYGExpandableSwitchItemNode: ListViewItemNode, ItemListItemNode {
                 insets.bottom = 0.0
             }
 
-            let (titleLayout, titleApply) = makeTitleLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: item.title, font: titleFont, textColor: item.presentationData.theme.list.itemPrimaryTextColor), backgroundColor: nil, maximumNumberOfLines: item.maximumNumberOfLines, truncationType: .end, constrainedSize: CGSize(width: params.width - leftInset - params.rightInset - 64.0 - 32.0, height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
-
+            // Measure the selection count before the title. Keep space for the arrow and both gaps.
+            let availableWidth = max(1.0, params.width - leftInset - params.rightInset - 95.0)
             // AYG: counter drawn in the list's own font, not a hardcoded bold 14.
             let titleValue = "\(item.subItems.filter(\.isSelected).count)/\(item.subItems.count)"
-            let (titleValueLayout, titleValueApply) = makeTitleValueLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: titleValue, font: Font.regular(item.presentationData.fontSize.itemListBaseFontSize), textColor: item.presentationData.theme.list.itemPrimaryTextColor), backgroundColor: nil, maximumNumberOfLines: 1, truncationType: .end, constrainedSize: CGSize(width: params.width - leftInset - params.rightInset - 64.0 - titleLayout.size.width, height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
+            let (titleValueLayout, titleValueApply) = makeTitleValueLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: titleValue, font: Font.regular(item.presentationData.fontSize.itemListBaseFontSize), textColor: item.presentationData.theme.list.itemPrimaryTextColor), backgroundColor: nil, maximumNumberOfLines: 1, truncationType: .end, constrainedSize: CGSize(width: floor(availableWidth * 0.35), height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
+
+            let (titleLayout, titleApply) = makeTitleLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: item.title, font: titleFont, textColor: item.presentationData.theme.list.itemPrimaryTextColor), backgroundColor: nil, maximumNumberOfLines: item.maximumNumberOfLines, truncationType: .end, constrainedSize: CGSize(width: max(1.0, availableWidth - titleValueLayout.size.width - 30.0), height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
 
             let verticalInset: CGFloat
             switch item.systemStyle {
diff --git a/submodules/AyuGramUI/Sources/AYGFiltersController.swift b/submodules/AyuGramUI/Sources/AYGFiltersController.swift
index 2351cbc701f868633a59cfdb2d4a1343c77dcdbc..95c9a5b040347c9faf4b6e112c5c3aac78e48840 100644
--- a/submodules/AyuGramUI/Sources/AYGFiltersController.swift
+++ b/submodules/AyuGramUI/Sources/AYGFiltersController.swift
@@ -388,15 +388,15 @@ private enum AYGFiltersEntry: ItemListNodeEntry {
         case let .generalHeader(text):
             return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
         case let .filtersEnabled(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("RegexFiltersEnable"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("RegexFiltersEnable"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleFiltersEnabled(value)
             })
         case let .filtersInChats(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("RegexFiltersEnableSharedInChats"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("RegexFiltersEnableSharedInChats"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleFiltersInChats(value)
             })
         case let .hideFromBlocked(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("FiltersHideFromBlocked"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("FiltersHideFromBlocked"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleHideFromBlocked(value)
             })
         case let .sharedFilters(count):
diff --git a/submodules/AyuGramUI/Sources/AYGGhostModeController.swift b/submodules/AyuGramUI/Sources/AYGGhostModeController.swift
index 04d318422388af57582cb00c013837f4125d7989..b8d75aee46af103b907f5464a1815cf2505748d9 100644
--- a/submodules/AyuGramUI/Sources/AYGGhostModeController.swift
+++ b/submodules/AyuGramUI/Sources/AYGGhostModeController.swift
@@ -237,11 +237,11 @@ private enum AYGGhostModeEntry: ItemListNodeEntry {
         case let .markReadFooter(text, _):
             return ItemListTextItem(presentationData: presentationData, text: .plain(text), sectionId: self.section)
         case let .markRead(value, _):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("MarkReadAfterAction"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("MarkReadAfterAction"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleMarkReadAfterAction(value)
             })
         case let .scheduled(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("UseScheduledMessages"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("UseScheduledMessages"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleUseScheduledMessages(value)
             })
         case let .withoutSound(value):
@@ -249,7 +249,7 @@ private enum AYGGhostModeEntry: ItemListNodeEntry {
                 arguments.openSendWithoutSound()
             })
         case let .suggestStory(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("SuggestGhostModeBeforeViewingStory"), value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygString("SuggestGhostModeBeforeViewingStory"), value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSuggestBeforeStory(value)
             })
         }
diff --git a/submodules/AyuGramUI/Sources/AYGSaturationItem.swift b/submodules/AyuGramUI/Sources/AYGSaturationItem.swift
new file mode 100644
index 0000000000000000000000000000000000000000..478ef3ae8785b069d42a638c69741b58d822fe0f
--- /dev/null
+++ b/submodules/AyuGramUI/Sources/AYGSaturationItem.swift
@@ -0,0 +1,193 @@
+import Foundation
+import UIKit
+import Display
+import AsyncDisplayKit
+import LegacyComponents
+import SwiftSignalKit
+import TelegramPresentationData
+import TelegramUIPreferences
+import ItemListUI
+import PresentationDataUtils
+import AccountContext
+
+final class AYGSaturationItem: ListViewItem, ItemListItem {
+    let presentationData: ItemListPresentationData
+    let percent: Int
+    let title: String
+    let example: String
+    let color: UIColor
+    let sectionId: ItemListSectionId
+    let changed: (Int) -> Void
+
+    init(presentationData: ItemListPresentationData, percent: Int, title: String, example: String, color: UIColor, sectionId: ItemListSectionId, changed: @escaping (Int) -> Void) {
+        self.presentationData = presentationData
+        self.percent = percent
+        self.title = title
+        self.example = example
+        self.color = color
+        self.sectionId = sectionId
+        self.changed = changed
+    }
+
+    func nodeConfiguredForParams(async: @escaping (@escaping () -> Void) -> Void, params: ListViewItemLayoutParams, synchronousLoads: Bool, neighbors: ListViewItemNeighbors, completion: @escaping (ListViewItemNode, @escaping () -> (Signal<Void, NoError>?, (ListViewItemApply) -> Void)) -> Void) {
+        async {
+            let node = AYGSaturationItemNode()
+            let (layout, apply) = node.asyncLayout()(self, params, itemListNeighbors(item: self, topFacet: neighbors.previous?.base(ItemListNeighborFacet.self), bottomFacet: neighbors.next?.base(ItemListNeighborFacet.self)))
+
+            node.contentSize = layout.contentSize
+            node.insets = layout.insets
+
+            Queue.mainQueue().async {
+                completion(node, {
+                    return (nil, { _ in apply() })
+                })
+            }
+        }
+    }
+
+    func updateNode(async: @escaping (@escaping () -> Void) -> Void, node: @escaping () -> ListViewItemNode, params: ListViewItemLayoutParams, neighbors: ListViewItemNeighbors, animation: ListViewItemUpdateAnimation, completion: @escaping (ListViewItemNodeLayout, @escaping (ListViewItemApply) -> Void) -> Void) {
+        Queue.mainQueue().async {
+            guard let nodeValue = node() as? AYGSaturationItemNode else {
+                assertionFailure()
+                return
+            }
+            let makeLayout = nodeValue.asyncLayout()
+            async {
+                let (layout, apply) = makeLayout(self, params, itemListNeighbors(item: self, topFacet: neighbors.previous?.base(ItemListNeighborFacet.self), bottomFacet: neighbors.next?.base(ItemListNeighborFacet.self)))
+                Queue.mainQueue().async {
+                    completion(layout, { _ in apply() })
+                }
+            }
+        }
+    }
+}
+
+private final class AYGSaturationItemNode: ListViewItemNode, ItemListItemNode {
+    var tag: ItemListItemTag? { return nil }
+
+    private var item: AYGSaturationItem?
+    // UIKit views are only accessed in didLoad and the main-thread apply block.
+    private lazy var heading = UILabel()
+    private lazy var cardView = UIView()
+    private lazy var minimumLabel = UILabel()
+    private lazy var maximumLabel = UILabel()
+    private lazy var valueLabel = UILabel()
+    private lazy var sliderView = UISlider()
+    private lazy var separatorView = UIView()
+    private lazy var exampleLabel = UILabel()
+
+    init() {
+        super.init(layerBacked: false)
+    }
+
+    override func didLoad() {
+        super.didLoad()
+        self.view.addSubview(self.heading)
+        self.view.addSubview(self.cardView)
+        self.cardView.layer.cornerRadius = 26.0
+        self.cardView.clipsToBounds = true
+        for label in [self.minimumLabel, self.maximumLabel, self.valueLabel, self.exampleLabel] {
+            self.cardView.addSubview(label)
+            label.textAlignment = .center
+            label.adjustsFontSizeToFitWidth = true
+            label.minimumScaleFactor = 0.65
+        }
+        self.heading.adjustsFontSizeToFitWidth = true
+        self.minimumLabel.text = "0%"
+        self.maximumLabel.text = "100%"
+        self.minimumLabel.textAlignment = .left
+        self.maximumLabel.textAlignment = .right
+        self.exampleLabel.clipsToBounds = true
+        self.cardView.addSubview(self.separatorView)
+        let slider = self.sliderView
+        slider.minimumValue = 0.0
+        slider.maximumValue = 100.0
+        slider.isContinuous = true
+        slider.semanticContentAttribute = .forceLeftToRight
+        slider.disablesInteractiveTransitionGestureRecognizer = true
+        slider.addTarget(self, action: #selector(self.valueChanged), for: .valueChanged)
+        slider.addTarget(self, action: #selector(self.finishTracking), for: [.touchUpInside, .touchUpOutside, .touchCancel])
+        self.cardView.addSubview(slider)
+    }
+
+    private func preview(_ percent: Int) {
+        guard let item = self.item else { return }
+        let dark = item.presentationData.theme.overallDarkAppearance
+        let color = PeerNameColors.aygAdjustedColor(item.color, dark: dark, percent: percent)
+        self.valueLabel.text = "\(percent)%"
+        self.sliderView.accessibilityValue = self.valueLabel.text
+        self.exampleLabel.textColor = color
+        self.exampleLabel.backgroundColor = color.withAlphaComponent(dark ? 0.10 : 0.08)
+    }
+
+    @objc private func valueChanged() {
+        let percent = Int(self.sliderView.value.rounded())
+        self.preview(percent)
+        // VoiceOver can change the value without a touch-up event.
+        if !self.sliderView.isTracking {
+            self.finishTracking()
+        }
+    }
+
+    @objc private func finishTracking() {
+        let percent = Int(self.sliderView.value.rounded())
+        self.sliderView.value = Float(percent)
+        self.preview(percent)
+        if let item = self.item, percent != item.percent {
+            item.changed(percent)
+        }
+    }
+
+    func asyncLayout() -> (AYGSaturationItem, ListViewItemLayoutParams, ItemListNeighbors) -> (ListViewItemNodeLayout, () -> Void) {
+        return { [weak self] item, params, neighbors in
+            let base = item.presentationData.fontSize.itemListBaseFontSize
+            let captionSize = max(12.0, floor(base * 13.0 / 17.0))
+            let headingHeight = captionSize + 16.0
+            let dividerY = base + 71.0
+            let sampleHeight = base + 7.0
+            let width = max(1.0, params.width - params.leftInset - params.rightInset)
+            let height = dividerY + sampleHeight + 28.0
+            let size = CGSize(width: params.width, height: headingHeight + height)
+            let layout = ListViewItemNodeLayout(contentSize: size, insets: itemListNeighborsGroupedInsets(neighbors, params))
+            return (layout, { [weak self] in
+                guard let self else { return }
+                self.item = item
+                // Ensure didLoad has installed the subviews before measuring the example.
+                let _ = self.view
+                let theme = item.presentationData.theme.list
+                self.heading.text = item.title
+                self.heading.font = Font.regular(captionSize)
+                self.heading.textColor = theme.itemSecondaryTextColor
+                self.heading.frame = CGRect(x: params.leftInset + 16.0, y: 0.0, width: max(1.0, width - 32.0), height: headingHeight)
+                self.cardView.frame = CGRect(x: params.leftInset, y: headingHeight, width: width, height: height)
+                self.cardView.backgroundColor = theme.itemBlocksBackgroundColor
+                let edge: CGFloat = 18.0
+                let third = max(1.0, floor((width - edge * 2.0) / 3.0))
+                for label in [self.minimumLabel, self.maximumLabel] {
+                    label.font = Font.regular(captionSize)
+                    label.textColor = theme.itemSecondaryTextColor
+                }
+                self.minimumLabel.frame = CGRect(x: edge, y: 10.0, width: third, height: base + 6.0)
+                self.maximumLabel.frame = CGRect(x: width - edge - third, y: 10.0, width: third, height: base + 6.0)
+                self.valueLabel.font = UIFont.monospacedDigitSystemFont(ofSize: base, weight: .regular)
+                self.valueLabel.textColor = theme.itemPrimaryTextColor
+                self.valueLabel.frame = CGRect(x: floor((width - third) * 0.5), y: 9.0, width: third, height: base + 6.0)
+                self.sliderView.frame = CGRect(x: 12.0, y: dividerY - 52.0, width: max(1.0, width - 24.0), height: 44.0)
+                self.sliderView.minimumTrackTintColor = theme.itemAccentColor
+                self.sliderView.maximumTrackTintColor = theme.itemPrimaryTextColor.withAlphaComponent(0.15)
+                self.sliderView.accessibilityLabel = item.title
+                self.separatorView.backgroundColor = theme.itemBlocksSeparatorColor
+                self.separatorView.frame = CGRect(x: 16.0, y: dividerY, width: max(1.0, width - 16.0), height: UIScreenPixel)
+                self.exampleLabel.text = item.example
+                self.exampleLabel.font = Font.semibold(captionSize + 1.0)
+                let sampleWidth = min(max(1.0, width - 32.0), ceil(self.exampleLabel.intrinsicContentSize.width) + 16.0)
+                self.exampleLabel.frame = CGRect(x: floor((width - sampleWidth) * 0.5), y: dividerY + 14.0, width: sampleWidth, height: sampleHeight)
+                self.exampleLabel.layer.cornerRadius = sampleHeight * 0.5
+                if !self.sliderView.isTracking {
+                    self.sliderView.value = Float(item.percent)
+                }
+                self.preview(Int(self.sliderView.value.rounded()))
+            })
+        }
+    }
+}
diff --git a/submodules/AyuGramUI/Sources/AYGSettingsCategory.swift b/submodules/AyuGramUI/Sources/AYGSettingsCategory.swift
index 498845fee9051773cdc170566c98bf4b5bcf9100..0bc3b2e148476b254bae95a33aa0b0d29bfa35c6 100644
--- a/submodules/AyuGramUI/Sources/AYGSettingsCategory.swift
+++ b/submodules/AyuGramUI/Sources/AYGSettingsCategory.swift
@@ -39,62 +39,3 @@ public enum AYGSettingsCategory: Int, CaseIterable {
         return generateTintedImage(image: UIImage(bundleImageName: self.iconName), color: theme.list.itemSecondaryTextColor)
     }
 }
-
-public enum AYGSettingsLink: Int, CaseIterable {
-    case channel
-    case chats
-    case translate
-    case documentation
-
-    public var title: String {
-        switch self {
-        case .channel: return aygString("AYGLinkChannel")
-        case .chats: return aygString("AYGLinkChats")
-        case .translate: return aygString("AYGLinkTranslate")
-        case .documentation: return aygString("DocsText")
-        }
-    }
-
-    public var value: String {
-        switch self {
-        // The channel row shows the channel's name rather than its username.
-        case .channel: return "GCONNECT"
-        case .chats: return "@gconnectpublic"
-        case .translate: return "Crowdin"
-        case .documentation: return "ayugram.one"
-        }
-    }
-
-    // Telegram peers are opened by username, not by URL — see the comment in
-    // AYGSettingsController for why.
-    public var username: String? {
-        switch self {
-        case .channel: return "g_tweaks"
-        case .chats: return "gconnectpublic"
-        case .translate, .documentation: return nil
-        }
-    }
-
-    public var url: String? {
-        switch self {
-        case .channel, .chats: return nil
-        // the only link stored unobfuscated in the APK
-        case .translate: return "https://crowdin.com/project/exteralocales"
-        case .documentation: return "https://ayugram.one"
-        }
-    }
-
-    // Android: msg_channel, msg_groups, msg_translate, msg_language.
-    var iconName: String {
-        switch self {
-        case .channel: return "AyuGram/AYGChannel"
-        case .chats: return "AyuGram/AYGChats"
-        case .translate: return "AyuGram/AYGTranslate"
-        case .documentation: return "AyuGram/AYGDocs"
-        }
-    }
-
-    func icon(theme: PresentationTheme) -> UIImage? {
-        return generateTintedImage(image: UIImage(bundleImageName: self.iconName), color: theme.list.itemSecondaryTextColor)
-    }
-}
diff --git a/submodules/AyuGramUI/Sources/AYGSettingsController.swift b/submodules/AyuGramUI/Sources/AYGSettingsController.swift
index 6d3246a1f0cce0eda6cc9efc73c6d8dcc6921dbb..d706890fa38b7a9ce9d61eec143f067aa59d91f6 100644
--- a/submodules/AyuGramUI/Sources/AYGSettingsController.swift
+++ b/submodules/AyuGramUI/Sources/AYGSettingsController.swift
@@ -13,16 +13,13 @@ import AppBundle
 private enum AYGSettingsSection: Int32 {
     case header
     case categories
-    case links
 }
 
 private final class AYGSettingsArguments {
     let openCategory: (AYGSettingsCategory) -> Void
-    let openLink: (AYGSettingsLink) -> Void
 
-    init(openCategory: @escaping (AYGSettingsCategory) -> Void, openLink: @escaping (AYGSettingsLink) -> Void) {
+    init(openCategory: @escaping (AYGSettingsCategory) -> Void) {
         self.openCategory = openCategory
-        self.openLink = openLink
     }
 }
 
@@ -30,17 +27,14 @@ private enum AYGSettingsEntry: ItemListNodeEntry {
     case header(String, String)
     case categoriesHeader(String)
     case category(AYGSettingsCategory)
-    case linksHeader(String)
-    case link(AYGSettingsLink)
+    case credit
 
     var section: ItemListSectionId {
         switch self {
         case .header:
             return AYGSettingsSection.header.rawValue
-        case .categoriesHeader, .category:
+        case .categoriesHeader, .category, .credit:
             return AYGSettingsSection.categories.rawValue
-        case .linksHeader, .link:
-            return AYGSettingsSection.links.rawValue
         }
     }
 
@@ -52,10 +46,8 @@ private enum AYGSettingsEntry: ItemListNodeEntry {
             return 1
         case let .category(category):
             return 2 + Int32(category.rawValue)
-        case .linksHeader:
+        case .credit:
             return 100
-        case let .link(link):
-            return 101 + Int32(link.rawValue)
         }
     }
 
@@ -68,7 +60,7 @@ private enum AYGSettingsEntry: ItemListNodeEntry {
         switch self {
         case let .header(title, version):
             return AYGHeaderItem(presentationData: presentationData, title: title, version: version, sectionId: self.section)
-        case let .categoriesHeader(text), let .linksHeader(text):
+        case let .categoriesHeader(text):
             return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
         case let .category(category):
             return ItemListDisclosureItem(
@@ -86,21 +78,8 @@ private enum AYGSettingsEntry: ItemListNodeEntry {
                     arguments.openCategory(category)
                 }
             )
-        case let .link(link):
-            return ItemListDisclosureItem(
-                presentationData: presentationData,
-                systemStyle: .glass,
-                icon: link.icon(theme: presentationData.theme),
-                title: link.title,
-                label: link.value,
-                labelStyle: .coloredText(presentationData.theme.list.itemAccentColor),
-                sectionId: self.section,
-                style: .blocks,
-                disclosureStyle: .none,
-                action: {
-                    arguments.openLink(link)
-                }
-            )
+        case .credit:
+            return ItemListTextItem(presentationData: presentationData, text: .plain("With love from kiqta"), sectionId: self.section, textAlignment: .center, additionalInsets: UIEdgeInsets(top: 8.0, left: 0.0, bottom: 8.0, right: 0.0))
         }
     }
 }
@@ -113,10 +92,7 @@ private func aygSettingsControllerEntries(version: String) -> [AYGSettingsEntry]
     for category in AYGSettingsCategory.allCases {
         entries.append(.category(category))
     }
-    entries.append(.linksHeader(aygString("LinksHeader").uppercased()))
-    for link in AYGSettingsLink.allCases {
-        entries.append(.link(link))
-    }
+    entries.append(.credit)
     return entries
 }
 
@@ -124,47 +100,8 @@ private func aygSettingsControllerEntries(version: String) -> [AYGSettingsEntry]
 public func aygSettingsController(context: AccountContext) -> ViewController {
     var pushImpl: ((ViewController) -> Void)?
 
-    var getNavigationControllerImpl: (() -> NavigationController?)?
-
     let arguments = AYGSettingsArguments(openCategory: { category in
         pushImpl?(aygCategoryController(context: context, category: category))
-    }, openLink: { link in
-        if let username = link.username {
-            // AYG: resolve the username and push the chat ourselves.
-            //
-            // openExternalUrl routes t.me links through navigateToChatController with
-            // the default `keepStack: .default`, which DROPS everything above the chat
-            // list — so swiping back from the channel landed in the root of Settings
-            // instead of here. Pushing onto our own navigation stack keeps this screen
-            // underneath, which is what Settings' own "Ask a Question" row does too.
-            let _ = (context.engine.peers.resolvePeerByName(name: username, referrer: nil)
-            |> mapToSignal { result -> Signal<EnginePeer?, NoError> in
-                switch result {
-                case .progress:
-                    return .complete()
-                case let .result(peer):
-                    return .single(peer)
-                }
-            }
-            |> take(1)
-            |> deliverOnMainQueue).startStandalone(next: { peer in
-                guard let peer else {
-                    return
-                }
-                pushImpl?(context.sharedContext.makeChatController(context: context, chatLocation: .peer(id: peer.id), subject: nil, botStart: nil, mode: .standard(.default), params: nil))
-            })
-        } else if let url = link.url {
-            let presentationData = context.sharedContext.currentPresentationData.with { $0 }
-            context.sharedContext.openExternalUrl(
-                context: context,
-                urlContext: .generic,
-                url: url,
-                forceExternal: false,
-                presentationData: presentationData,
-                navigationController: getNavigationControllerImpl?(),
-                dismissInput: {}
-            )
-        }
     })
 
     let version = (Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String) ?? ""
@@ -193,8 +130,5 @@ public func aygSettingsController(context: AccountContext) -> ViewController {
     pushImpl = { [weak controller] c in
         controller?.push(c)
     }
-    getNavigationControllerImpl = { [weak controller] in
-        return controller?.navigationController as? NavigationController
-    }
     return controller
 }
diff --git a/submodules/AyuGramUI/Sources/AYGSpyController.swift b/submodules/AyuGramUI/Sources/AYGSpyController.swift
index f2d113e0d4abc1b97180ca585d990e3375acb986..e71f2e05ec52aa923299d6f50bde74d63464c2b1 100644
--- a/submodules/AyuGramUI/Sources/AYGSpyController.swift
+++ b/submodules/AyuGramUI/Sources/AYGSpyController.swift
@@ -410,23 +410,23 @@ private enum AYGSpyEntry: ItemListNodeEntry {
         case let .essentialsHeader(text), let .maxSizeHeader(text):
             return ItemListSectionHeaderItem(presentationData: presentationData, text: text, sectionId: self.section)
         case let .saveDeleted(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveDeletedMessages, value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveDeletedMessages, value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSaveDeletedMessages(value)
             })
         case let .saveHistory(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveMessagesHistory, value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveMessagesHistory, value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSaveMessagesHistory(value)
             })
         case let .saveForBots(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveForBots, value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveForBots, value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSaveForBots(value)
             })
         case let .saveReadDate(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveReadMarks, value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveReadMarks, value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSaveReadDate(value)
             })
         case let .saveLocalOnline(value):
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveLocalOnline, value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveLocalOnline, value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSaveLocalOnline(value)
             })
         case let .saveMedia(value):
@@ -438,7 +438,7 @@ private enum AYGSpyEntry: ItemListNodeEntry {
                     arguments.openMediaSaving()
                 }
             }
-            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveMedia, text: aygSpySaveMediaHint, value: value, sectionId: self.section, style: .blocks, updated: { value in
+            return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: aygSpySaveMedia, text: aygSpySaveMediaHint, value: value, wrapAroundSwitch: true, sectionId: self.section, style: .blocks, updated: { value in
                 arguments.toggleSaveMedia(value)
             }, action: openSheet)
         case let .savePath(folder):
diff --git a/submodules/Display/Source/AYGMarkArtwork.swift b/submodules/Display/Source/AYGMarkArtwork.swift
new file mode 100644
index 0000000000000000000000000000000000000000..a4b5821ce221c52d9d173ec48d10c6ab24c336be
--- /dev/null
+++ b/submodules/Display/Source/AYGMarkArtwork.swift
@@ -0,0 +1,15 @@
+import UIKit
+
+// The same untinted system emoji is used by the timestamp and its settings preview.
+// Static initialization is thread-safe, including during background message layout.
+public enum AYGMarkArtwork {
+    public static let broom: UIImage = {
+        let size = CGSize(width: 16.0, height: 16.0)
+        let text = NSAttributedString(string: "🧹", attributes: [.font: UIFont.systemFont(ofSize: 13.0)])
+        let glyph = text.size()
+        let renderer = UIGraphicsImageRenderer(size: size)
+        return renderer.image { _ in
+            text.draw(at: CGPoint(x: (size.width - glyph.width) * 0.5, y: (size.height - glyph.height) * 0.5))
+        }.withRenderingMode(.alwaysOriginal)
+    }()
+}
diff --git a/submodules/ItemListUI/Sources/Items/ItemListSwitchItem.swift b/submodules/ItemListUI/Sources/Items/ItemListSwitchItem.swift
index a43101e4d1eb0464ce1230d24b9c4b0588a93f31..47c009ef10d865790344de81036d7edefd2ca6e1 100644
--- a/submodules/ItemListUI/Sources/Items/ItemListSwitchItem.swift
+++ b/submodules/ItemListUI/Sources/Items/ItemListSwitchItem.swift
@@ -33,6 +33,7 @@ public class ItemListSwitchItem: ListViewItem, ItemListItem {
     let displayLocked: Bool
     let disableLeadingInset: Bool
     let maximumNumberOfLines: Int
+    let wrapAroundSwitch: Bool
     let noCorners: Bool
     public let sectionId: ItemListSectionId
     let style: ItemListStyle
@@ -41,7 +42,7 @@ public class ItemListSwitchItem: ListViewItem, ItemListItem {
     let action: (() -> Void)?
     public let tag: ItemListItemTag?
     
-    public init(presentationData: ItemListPresentationData, systemStyle: ItemListSystemStyle = .legacy, icon: UIImage? = nil, title: String, text: String? = nil, textColor: TextColor = .primary, titleBadgeComponent: AnyComponent<Empty>? = nil, value: Bool, type: ItemListSwitchItemNodeType = .regular, enableInteractiveChanges: Bool = true, enabled: Bool = true, displayLocked: Bool = false, disableLeadingInset: Bool = false, maximumNumberOfLines: Int = 1, noCorners: Bool = false, sectionId: ItemListSectionId, style: ItemListStyle, updated: @escaping (Bool) -> Void, activatedWhileDisabled: @escaping () -> Void = {}, action: (() -> Void)? = nil, tag: ItemListItemTag? = nil) {
+    public init(presentationData: ItemListPresentationData, systemStyle: ItemListSystemStyle = .legacy, icon: UIImage? = nil, title: String, text: String? = nil, textColor: TextColor = .primary, titleBadgeComponent: AnyComponent<Empty>? = nil, value: Bool, type: ItemListSwitchItemNodeType = .regular, enableInteractiveChanges: Bool = true, enabled: Bool = true, displayLocked: Bool = false, disableLeadingInset: Bool = false, maximumNumberOfLines: Int = 1, wrapAroundSwitch: Bool = false, noCorners: Bool = false, sectionId: ItemListSectionId, style: ItemListStyle, updated: @escaping (Bool) -> Void, activatedWhileDisabled: @escaping () -> Void = {}, action: (() -> Void)? = nil, tag: ItemListItemTag? = nil) {
         self.presentationData = presentationData
         self.systemStyle = systemStyle
         self.icon = icon
@@ -55,7 +56,8 @@ public class ItemListSwitchItem: ListViewItem, ItemListItem {
         self.enabled = enabled
         self.displayLocked = displayLocked
         self.disableLeadingInset = disableLeadingInset
-        self.maximumNumberOfLines = maximumNumberOfLines
+        self.maximumNumberOfLines = wrapAroundSwitch ? 0 : maximumNumberOfLines
+        self.wrapAroundSwitch = wrapAroundSwitch
         self.noCorners = noCorners
         self.sectionId = sectionId
         self.style = style
@@ -348,7 +350,11 @@ public class ItemListSwitchItemNode: ListViewItemNode, ItemListItemNode {
                 insets.bottom = 0.0
             }
             
-            let (titleLayout, titleApply) = makeTitleLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: item.title, font: titleFont, textColor: item.presentationData.theme.list.itemPrimaryTextColor), backgroundColor: nil, maximumNumberOfLines: item.maximumNumberOfLines, truncationType: .end, constrainedSize: CGSize(width: params.width - leftInset - params.rightInset - 64.0, height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
+            // The wide glass switch needs room for its own width, trailing inset and text gutter.
+            let rowWidth = params.width - leftInset - params.rightInset
+            let titleWidth = max(1.0, rowWidth - (item.wrapAroundSwitch ? 95.0 : 64.0))
+            let subtitleWidth = max(1.0, rowWidth - (item.wrapAroundSwitch ? 95.0 : 84.0))
+            let (titleLayout, titleApply) = makeTitleLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: item.title, font: titleFont, textColor: item.presentationData.theme.list.itemPrimaryTextColor), backgroundColor: nil, maximumNumberOfLines: item.maximumNumberOfLines, truncationType: .end, constrainedSize: CGSize(width: titleWidth, height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
             
             contentSize.height = max(contentSize.height, titleLayout.size.height + topInset * 2.0)
             
@@ -362,7 +368,7 @@ public class ItemListSwitchItemNode: ListViewItemNode, ItemListItemNode {
                 case .accent:
                     textColor = item.presentationData.theme.list.itemAccentColor
                 }
-                let (textLayout, textApply) = makeTextLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: text, font: textFont, textColor: textColor), backgroundColor: nil, maximumNumberOfLines: 0, truncationType: .end, constrainedSize: CGSize(width: params.width - leftInset - params.rightInset - 84.0, height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
+                let (textLayout, textApply) = makeTextLayout(TextNodeLayoutArguments(attributedString: NSAttributedString(string: text, font: textFont, textColor: textColor), backgroundColor: nil, maximumNumberOfLines: 0, truncationType: .end, constrainedSize: CGSize(width: subtitleWidth, height: CGFloat.greatestFiniteMagnitude), alignment: .natural, cutout: nil, insets: UIEdgeInsets()))
                 contentSize.height += -1.0 + textLayout.size.height
                 textLayoutAndApply = (textLayout, textApply)
             }
diff --git a/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationManager.swift b/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationManager.swift
index 4aca518c4d59b3298587f2f9ee2b842e05dece20..7871d56fb840c4b449d2c896a9cee2427e7cf6fb 100644
--- a/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationManager.swift
+++ b/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationManager.swift
@@ -28,6 +28,8 @@ public final class AYGCustomizationManager {
         static let deletedMarkColor = "AYG.customization.deletedMarkColor"
         static let localPremium = "AYG.customization.localPremium"
         static let disableAds = "AYG.customization.disableAds"
+        static let snowEnabled = "AYG.customization.snowEnabled"
+        static let personalColorSaturation = "AYG.customization.personalColorSaturation"
         static let displayGhostStatus = "AYG.customization.displayGhostStatus"
         static let sawLocalPremiumAlert = "AYG.customization.sawLocalPremiumAlert"
     }
@@ -95,6 +97,12 @@ public final class AYGCustomizationManager {
         if let value = self.defaults.object(forKey: Keys.sawLocalPremiumAlert) as? NSNumber {
             result.sawLocalPremiumAlert = value.boolValue
         }
+        if let value = self.defaults.object(forKey: Keys.snowEnabled) as? NSNumber {
+            result.snowEnabled = value.boolValue
+        }
+        if let value = self.defaults.object(forKey: Keys.personalColorSaturation) as? NSNumber {
+            result.personalColorSaturation = max(0, min(100, value.intValue))
+        }
         self.cached = result
         return result
     }
@@ -108,11 +116,18 @@ public final class AYGCustomizationManager {
         var settings = self.loadLocked()
         let previous = settings
         f(&settings)
+        settings.personalColorSaturation = max(0, min(100, settings.personalColorSaturation))
         guard settings != previous else {
             self.lock.unlock()
             return
         }
         self.cached = settings
+        if previous.snowEnabled != settings.snowEnabled {
+            self.defaults.set(settings.snowEnabled, forKey: Keys.snowEnabled)
+        }
+        if previous.personalColorSaturation != settings.personalColorSaturation {
+            self.defaults.set(settings.personalColorSaturation, forKey: Keys.personalColorSaturation)
+        }
         self.defaults.set(settings.semiTransparentDeletedMessages, forKey: Keys.semiTransparentDeletedMessages)
         self.defaults.set(settings.deletedMark.rawValue, forKey: Keys.deletedMark)
         self.defaults.set(settings.deletedMarkColor, forKey: Keys.deletedMarkColor)
diff --git a/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationSettings.swift b/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationSettings.swift
index fa02c0008a03b3dd7637cdbc11fba4f66bc35faa..8b32915533742d42c93737230dcc20a471319f74 100644
--- a/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationSettings.swift
+++ b/submodules/TelegramCore/Sources/AYGCustomization/AYGCustomizationSettings.swift
@@ -19,13 +19,14 @@ public enum AYGDeletedMark: Int, Codable, CaseIterable {
     case trashBin = 1
     case cross = 2
     case eyeCrossed = 3
+    case broom = 4
 
     /// The asset drawn *inside* a bubble. Android uses `Theme.chat_trashBinDrawable`
     /// and friends here — the 14dp artwork, not the 22dp `_preview` set the settings
     /// row and the picker use.
     public var inlineImageName: String? {
         switch self {
-        case .none:
+        case .none, .broom:
             return nil
         case .trashBin:
             return "AyuGram/AYGCustomMarkTrashBinInline"
@@ -40,7 +41,7 @@ public enum AYGDeletedMark: Int, Codable, CaseIterable {
     /// (`AyuMessageUtils.getDeletedIconPreviewDrawable`, which returns null for `.none`).
     public var previewImageName: String? {
         switch self {
-        case .none:
+        case .none, .broom:
             return nil
         case .trashBin:
             return "AyuGram/AYGCustomMarkTrashBin"
@@ -80,6 +81,8 @@ public struct AYGCustomizationSettings: Codable, Equatable {
     /// AyuGram defaults this **on**: sponsored messages are hidden until asked for.
     public var disableAds: Bool
     public var displayGhostStatus: Bool
+    public var snowEnabled: Bool
+    public var personalColorSaturation: Int
     /// AyuGram's `sawLocalPremiumAlert` — the "no increased limits" warning is shown
     /// once ever, not once per visit.
     public var sawLocalPremiumAlert: Bool
@@ -91,6 +94,8 @@ public struct AYGCustomizationSettings: Codable, Equatable {
         localPremium: Bool = false,
         disableAds: Bool = true,
         displayGhostStatus: Bool = false,
+        snowEnabled: Bool = false,
+        personalColorSaturation: Int = 100,
         sawLocalPremiumAlert: Bool = false
     ) {
         self.semiTransparentDeletedMessages = semiTransparentDeletedMessages
@@ -99,6 +104,8 @@ public struct AYGCustomizationSettings: Codable, Equatable {
         self.localPremium = localPremium
         self.disableAds = disableAds
         self.displayGhostStatus = displayGhostStatus
+        self.snowEnabled = snowEnabled
+        self.personalColorSaturation = max(0, min(100, personalColorSaturation))
         self.sawLocalPremiumAlert = sawLocalPremiumAlert
     }
 
@@ -113,6 +120,9 @@ public struct AYGCustomizationSettings: Codable, Equatable {
         self.localPremium = try container.decodeIfPresent(Bool.self, forKey: .localPremium) ?? fallback.localPremium
         self.disableAds = try container.decodeIfPresent(Bool.self, forKey: .disableAds) ?? fallback.disableAds
         self.displayGhostStatus = try container.decodeIfPresent(Bool.self, forKey: .displayGhostStatus) ?? fallback.displayGhostStatus
+        self.snowEnabled = try container.decodeIfPresent(Bool.self, forKey: .snowEnabled) ?? fallback.snowEnabled
+        let saturation = try container.decodeIfPresent(Int.self, forKey: .personalColorSaturation) ?? fallback.personalColorSaturation
+        self.personalColorSaturation = max(0, min(100, saturation))
         self.sawLocalPremiumAlert = try container.decodeIfPresent(Bool.self, forKey: .sawLocalPremiumAlert) ?? fallback.sawLocalPremiumAlert
     }
 
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageAttachedContentNode/Sources/ChatMessageAttachedContentNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageAttachedContentNode/Sources/ChatMessageAttachedContentNode.swift
index 0efa71a50c8fcead3b6a96e1012747b7e2998f7b..4d084b78b963555677b7425111b62ca4568293a2 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageAttachedContentNode/Sources/ChatMessageAttachedContentNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageAttachedContentNode/Sources/ChatMessageAttachedContentNode.swift
@@ -260,9 +260,9 @@ public final class ChatMessageAttachedContentNode: ASDisplayNode {
             var giftEmojiFileId: Int64?
             switch author?.nameColor {
             case let .preset(nameColor):
-                nameColors = context.peerNameColors.get(nameColor, dark: presentationData.theme.theme.overallDarkAppearance)
+                nameColors = context.peerNameColors.get(nameColor, dark: presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: presentationData.theme.theme.overallDarkAppearance)
             case let .collectible(collectibleColor):
-                nameColors = collectibleColor.peerNameColors(dark: presentationData.theme.theme.overallDarkAppearance)
+                nameColors = collectibleColor.peerNameColors(dark: presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: presentationData.theme.theme.overallDarkAppearance)
                 if displayGiftIcon && displayLine && !isAd {
                     giftEmojiFileId = collectibleColor.giftEmojiFileId
                 }
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageBubbleItemNode/Sources/ChatMessageBubbleItemNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageBubbleItemNode/Sources/ChatMessageBubbleItemNode.swift
index 2b38781175f8fea1be1f52f77c02b2695ac7940a..80029b7dd82e5de3029047e5a313198e457a33ad 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageBubbleItemNode/Sources/ChatMessageBubbleItemNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageBubbleItemNode/Sources/ChatMessageBubbleItemNode.swift
@@ -2743,9 +2743,9 @@ public class ChatMessageBubbleItemNode: ChatMessageItemView, ChatMessagePreviewI
             let nameColors: PeerNameColors.Colors?
             switch peer.nameColor {
             case let .preset(nameColor):
-                nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
             case let .collectible(collectibleColor):
-                nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
+                nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
             default:
                 nameColors = nil
             }
@@ -2754,11 +2754,11 @@ public class ChatMessageBubbleItemNode: ChatMessageItemView, ChatMessagePreviewI
             let nameColors: PeerNameColors.Colors
             switch effectiveAuthor.nameColor {
             case let .preset(nameColor):
-                nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
             case let .collectible(collectibleColor):
-                nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
+                nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
             default:
-                nameColors = item.context.peerNameColors.get(.blue, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                nameColors = item.context.peerNameColors.get(.blue, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
             }
             let color: UIColor
             if incoming && isBubblelessBotAuthor(effectiveAuthor, bubbleMode: item.presentationData.chatBubbleCorners.bubbleMode) {
@@ -2783,9 +2783,9 @@ public class ChatMessageBubbleItemNode: ChatMessageItemView, ChatMessagePreviewI
                 let nameColors: PeerNameColors.Colors?
                 switch peer.nameColor {
                 case let .preset(nameColor):
-                    nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                    nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                 case let .collectible(collectibleColor):
-                    nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
+                    nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                 default:
                     nameColors = nil
                 }
@@ -2801,11 +2801,11 @@ public class ChatMessageBubbleItemNode: ChatMessageItemView, ChatMessagePreviewI
                 let nameColors: PeerNameColors.Colors
                 switch effectiveAuthor.nameColor {
                 case let .preset(nameColor):
-                    nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                    nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                 case let .collectible(collectibleColor):
-                    nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
+                    nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                 default:
-                    nameColors = item.context.peerNameColors.get(.blue, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                    nameColors = item.context.peerNameColors.get(.blue, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                 }
                 let color: UIColor
                 if incoming && isBubblelessBotAuthor(effectiveAuthor, bubbleMode: item.presentationData.chatBubbleCorners.bubbleMode) {
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageContactBubbleContentNode/Sources/ChatMessageContactBubbleContentNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageContactBubbleContentNode/Sources/ChatMessageContactBubbleContentNode.swift
index 360e62b26836764dd5cb88ba685cd72407fd0900..d6a707600eef6ebd8dbdd340d488ce54f5458585 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageContactBubbleContentNode/Sources/ChatMessageContactBubbleContentNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageContactBubbleContentNode/Sources/ChatMessageContactBubbleContentNode.swift
@@ -119,9 +119,9 @@ public class ChatMessageContactBubbleContentNode: ChatMessageBubbleContentNode {
             let nameColors: PeerNameColors.Colors?
             switch contactPeer?.nameColor {
             case let .preset(nameColor):
-                nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
             case let .collectible(collectibleColor):
-                nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
+                nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
             default:
                 nameColors = nil
             }
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageDateAndStatusNode/Sources/AYGDeletedMarkStatusIcon.swift b/submodules/TelegramUI/Components/Chat/ChatMessageDateAndStatusNode/Sources/AYGDeletedMarkStatusIcon.swift
index 7264dbd76eca7803c733bcb46555b6448a09dfde..281c22c2c12f3210c64346b94c982d869b2dd7fa 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageDateAndStatusNode/Sources/AYGDeletedMarkStatusIcon.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageDateAndStatusNode/Sources/AYGDeletedMarkStatusIcon.swift
@@ -73,6 +73,9 @@ func aygDeletedMarkStatusImage(defaultColor: UIColor) -> UIImage? {
     guard settings.deletedMark != .none else {
         return nil
     }
+    if settings.deletedMark == .broom {
+        return AYGMarkArtwork.broom
+    }
     var color = defaultColor
     if let value = AYGCustomizationSettings.deletedMarkColorValue(settings.deletedMarkColor) {
         color = UIColor(rgb: value)
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageForwardInfoNode/Sources/ChatMessageForwardInfoNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageForwardInfoNode/Sources/ChatMessageForwardInfoNode.swift
index cdd893f10c2d17039f9ea566b2a3614cec2730cc..481c9766c59b4e0087e13936595e6f43e5fe7767 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageForwardInfoNode/Sources/ChatMessageForwardInfoNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageForwardInfoNode/Sources/ChatMessageForwardInfoNode.swift
@@ -361,9 +361,9 @@ public class ChatMessageForwardInfoNode: ASDisplayNode {
                         if let nameColor = peer?.nameColor {
                             switch nameColor {
                             case let .preset(nameColor):
-                                titleColor = context.peerNameColors.get(nameColor, dark: presentationData.theme.theme.overallDarkAppearance).main
+                                titleColor = context.peerNameColors.get(nameColor, dark: presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: presentationData.theme.theme.overallDarkAppearance).main
                             case let .collectible(collectibleColor):
-                                titleColor = collectibleColor.mainColor(dark: presentationData.theme.theme.overallDarkAppearance)
+                                titleColor = collectibleColor.peerNameColors(dark: presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: presentationData.theme.theme.overallDarkAppearance).main
                             }
                         } else {
                             titleColor = presentationData.theme.theme.chat.message.incoming.accentTextColor
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageGiveawayBubbleContentNode/Sources/ChatMessageGiveawayBubbleContentNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageGiveawayBubbleContentNode/Sources/ChatMessageGiveawayBubbleContentNode.swift
index 8f9be8167d0d840a99719b13c1083742d2489f02..304e8389ca60bf45ad6940c6b2d64a85ba0817bd 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageGiveawayBubbleContentNode/Sources/ChatMessageGiveawayBubbleContentNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageGiveawayBubbleContentNode/Sources/ChatMessageGiveawayBubbleContentNode.swift
@@ -1011,9 +1011,9 @@ private final class PeerButtonsStackNode: ASDisplayNode {
                 if incoming, let nameColor = peer.nameColor, makeChannelButtonLayouts.count > 1 {
                     switch nameColor {
                     case let .preset(nameColor):
-                        titleColor = context.peerNameColors.get(nameColor, dark: dark).main
+                        titleColor = context.peerNameColors.get(nameColor, dark: dark).aygChatColors(dark: dark).main
                     case let .collectible(collectibleColor):
-                        titleColor = collectibleColor.mainColor(dark: dark)
+                        titleColor = collectibleColor.peerNameColors(dark: dark).aygChatColors(dark: dark).main
                     }
                     backgroundColor = titleColor.withAlphaComponent(0.1)
                 }
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageItemView/Sources/ChatMessageBubblelessHeaderNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageItemView/Sources/ChatMessageBubblelessHeaderNode.swift
index 3e6f22a23ae37350a169d1db25bf432ca4059aff..94497589015ef7a34cbf0230b29a03a1041c1092 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageItemView/Sources/ChatMessageBubblelessHeaderNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageItemView/Sources/ChatMessageBubblelessHeaderNode.swift
@@ -89,11 +89,11 @@ public final class ChatMessageBubblelessHeaderNode: ASDisplayNode {
             let nameColor: UIColor
             switch author.nameColor {
             case let .preset(nameColorValue):
-                nameColor = item.context.peerNameColors.get(nameColorValue, dark: theme.overallDarkAppearance).main
+                nameColor = item.context.peerNameColors.get(nameColorValue, dark: theme.overallDarkAppearance).aygChatColors(dark: theme.overallDarkAppearance).main
             case let .collectible(collectibleColor):
-                nameColor = collectibleColor.peerNameColors(dark: theme.overallDarkAppearance).main
+                nameColor = collectibleColor.peerNameColors(dark: theme.overallDarkAppearance).aygChatColors(dark: theme.overallDarkAppearance).main
             default:
-                nameColor = item.context.peerNameColors.get(.blue, dark: theme.overallDarkAppearance).main
+                nameColor = item.context.peerNameColors.get(.blue, dark: theme.overallDarkAppearance).aygChatColors(dark: theme.overallDarkAppearance).main
             }
 
             let dateSpacing = chatMessageBubblelessHeaderTimeSpacing
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageReplyInfoNode/Sources/ChatMessageReplyInfoNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageReplyInfoNode/Sources/ChatMessageReplyInfoNode.swift
index 490443fc48020618cc67bd9c1b0cd8580e1a6710..e34a5c6cc1cb6c5b1395ae9c98a0115c3a3546b6 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageReplyInfoNode/Sources/ChatMessageReplyInfoNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageReplyInfoNode/Sources/ChatMessageReplyInfoNode.swift
@@ -245,12 +245,12 @@ public class ChatMessageReplyInfoNode: ASDisplayNode {
             var giftEmojiFileId: Int64?
             switch author?.nameColor {
             case let .preset(nameColor):
-                let colors = arguments.context.peerNameColors.get(nameColor, dark: arguments.presentationData.theme.theme.overallDarkAppearance)
+                let colors = arguments.context.peerNameColors.get(nameColor, dark: arguments.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: arguments.presentationData.theme.theme.overallDarkAppearance)
                 authorNameColor = colors.main
                 dashSecondaryColor = colors.secondary
                 dashTertiaryColor = colors.tertiary
             case let .collectible(collectibleColor):
-                let colors = collectibleColor.peerNameColors(dark: arguments.presentationData.theme.theme.overallDarkAppearance)
+                let colors = collectibleColor.peerNameColors(dark: arguments.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: arguments.presentationData.theme.theme.overallDarkAppearance)
                 authorNameColor = colors.main
                 dashSecondaryColor = colors.secondary
                 dashTertiaryColor = colors.tertiary
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageRichDataBubbleContentNode/Sources/ChatMessageRichDataBubbleContentNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageRichDataBubbleContentNode/Sources/ChatMessageRichDataBubbleContentNode.swift
index aa685052c34104ab0efd93acb43637ce15714c9a..4f6a156008dc74ec51e089f050b1ff886f4a998a 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageRichDataBubbleContentNode/Sources/ChatMessageRichDataBubbleContentNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageRichDataBubbleContentNode/Sources/ChatMessageRichDataBubbleContentNode.swift
@@ -811,9 +811,9 @@ public class ChatMessageRichDataBubbleContentNode: ChatMessageBubbleContentNode
                 let nameColors: PeerNameColors.Colors?
                 switch author?.nameColor {
                 case let .preset(nameColor):
-                    nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                    nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                 case let .collectible(collectibleColor):
-                    nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
+                    nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                 default:
                     nameColors = nil
                 }
diff --git a/submodules/TelegramUI/Components/Chat/ChatMessageTextBubbleContentNode/Sources/ChatMessageTextBubbleContentNode.swift b/submodules/TelegramUI/Components/Chat/ChatMessageTextBubbleContentNode/Sources/ChatMessageTextBubbleContentNode.swift
index b0df9dbcc91967b24926397e017024acebbf3555..53cd9a7913e2cd54acfb71f213ae8f528a891db6 100644
--- a/submodules/TelegramUI/Components/Chat/ChatMessageTextBubbleContentNode/Sources/ChatMessageTextBubbleContentNode.swift
+++ b/submodules/TelegramUI/Components/Chat/ChatMessageTextBubbleContentNode/Sources/ChatMessageTextBubbleContentNode.swift
@@ -543,9 +543,9 @@ public class ChatMessageTextBubbleContentNode: ChatMessageBubbleContentNode {
                     let nameColors: PeerNameColors.Colors?
                     switch author?.nameColor {
                     case let .preset(nameColor):
-                        nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance)
+                        nameColors = item.context.peerNameColors.get(nameColor, dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                     case let .collectible(collectibleColor):
-                        nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
+                        nameColors = collectibleColor.peerNameColors(dark: item.presentationData.theme.theme.overallDarkAppearance).aygChatColors(dark: item.presentationData.theme.theme.overallDarkAppearance)
                     default:
                         nameColors = nil
                     }
diff --git a/submodules/TelegramUI/Sources/AYGChatSnowNode.swift b/submodules/TelegramUI/Sources/AYGChatSnowNode.swift
new file mode 100644
index 0000000000000000000000000000000000000000..7f2464e2834e94702d1436074e7f3dc5327a2137
--- /dev/null
+++ b/submodules/TelegramUI/Sources/AYGChatSnowNode.swift
@@ -0,0 +1,151 @@
+import Foundation
+import UIKit
+import QuartzCore
+import AsyncDisplayKit
+
+// One layer per flake, sharing a single texture. Core Animation handles each
+// trajectory without a display link, an event target, or redraws while scrolling.
+final class AYGChatSnowNode: ASDisplayNode {
+    private var fieldSize: CGSize = .zero
+    private var renderedSize: CGSize = .zero
+    private var onScreen = false
+    private var appActive = true
+    private var enabled = false
+    private var particles: [CALayer] = []
+
+    override init() {
+        super.init()
+        self.isUserInteractionEnabled = false
+        self.isAccessibilityElement = false
+        self.clipsToBounds = true
+    }
+
+    override func didLoad() {
+        super.didLoad()
+        NotificationCenter.default.addObserver(self, selector: #selector(self.resumeSnow(_:)), name: UIApplication.didBecomeActiveNotification, object: nil)
+        NotificationCenter.default.addObserver(self, selector: #selector(self.suspendSnow(_:)), name: UIApplication.willResignActiveNotification, object: nil)
+    }
+
+    deinit {
+        NotificationCenter.default.removeObserver(self)
+    }
+
+    override func didEnterHierarchy() {
+        super.didEnterHierarchy()
+        self.onScreen = true
+        self.updateParticles()
+    }
+
+    override func didExitHierarchy() {
+        super.didExitHierarchy()
+        self.onScreen = false
+        self.updateParticles()
+    }
+
+    @objc private func resumeSnow(_ notification: Notification) {
+        self.appActive = true
+        self.updateParticles()
+    }
+
+    @objc private func suspendSnow(_ notification: Notification) {
+        self.appActive = false
+        self.updateParticles()
+    }
+
+    func setSnowEnabled(_ value: Bool) {
+        self.enabled = value
+        self.updateParticles()
+    }
+
+    func updateField(size: CGSize) {
+        self.fieldSize = size
+        self.updateParticles()
+    }
+
+    private static let crystal: CGImage? = {
+        let renderer = UIGraphicsImageRenderer(size: CGSize(width: 14.0, height: 14.0))
+        return renderer.image { output in
+            let context = output.cgContext
+            context.translateBy(x: 7.0, y: 7.0)
+            context.setStrokeColor(UIColor.white.cgColor)
+            context.setLineCap(.round)
+            context.setLineJoin(.round)
+            context.setLineWidth(1.35)
+            for _ in 0 ..< 6 {
+                context.move(to: .zero)
+                context.addLine(to: CGPoint(x: 0.0, y: -6.0))
+                context.move(to: CGPoint(x: -1.65, y: -4.85))
+                context.addLine(to: CGPoint(x: 0.0, y: -3.1))
+                context.addLine(to: CGPoint(x: 1.65, y: -4.85))
+                context.rotate(by: .pi / 3.0)
+            }
+            context.strokePath()
+        }.cgImage
+    }()
+
+    private func updateParticles() {
+        let size = self.enabled && self.appActive && self.onScreen ? self.fieldSize : CGSize.zero
+        guard size != self.renderedSize else { return }
+        self.renderedSize = size
+        for particle in self.particles {
+            particle.removeFromSuperlayer()
+        }
+        self.particles.removeAll(keepingCapacity: true)
+        guard size.width > 0.0, size.height > 0.0 else { return }
+        let count = min(165, max(1, Int((size.width * size.height / 3900.0).rounded())))
+        CATransaction.begin()
+        CATransaction.setDisableActions(true)
+        for index in 0 ..< count {
+            let distant = index % 3 == 0
+            let diameter: CGFloat = distant ? .random(in: 1.0 ... 2.4) : .random(in: 4.0 ... 11.5)
+            let particle = CALayer()
+            particle.bounds = CGRect(x: 0, y: 0, width: diameter, height: diameter)
+            if distant {
+                particle.backgroundColor = UIColor.white.cgColor
+                particle.cornerRadius = diameter * 0.5
+            } else {
+                particle.contents = AYGChatSnowNode.crystal
+                particle.minificationFilter = .trilinear
+            }
+            particle.opacity = Float.random(in: 0.30 ... 0.68)
+            let x = CGFloat.random(in: 0.0 ... size.width)
+            particle.position = CGPoint(x: x, y: -10.0)
+            self.layer.addSublayer(particle)
+            self.particles.append(particle)
+
+            let speed = 16.0 + 2.75 * diameter + CGFloat.random(in: 0.0 ... 11.0)
+            let duration = Double((size.height + 20.0) / speed)
+            // Stratifying the initial phase fills the viewport on the first frame.
+            let phase = (Double(index) + Double.random(in: 0.0 ..< 1.0)) / Double(count)
+            let fall = CABasicAnimation(keyPath: "position.y")
+            fall.fromValue = -10.0
+            fall.toValue = size.height + 10.0
+            fall.duration = duration
+            fall.repeatCount = .infinity
+            fall.timeOffset = phase * duration
+            particle.add(fall, forKey: "fall")
+
+            let sway = CABasicAnimation(keyPath: "position.x")
+            let drift = CGFloat.random(in: 4.0 ... 22.0)
+            sway.fromValue = x - drift
+            sway.toValue = x + drift
+            sway.duration = Double.random(in: 2.4 ... 5.2)
+            sway.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
+            sway.autoreverses = true
+            sway.repeatCount = .infinity
+            sway.timeOffset = Double.random(in: 0.0 ... 10.0)
+            particle.add(sway, forKey: "sway")
+
+            if !distant {
+                let turn = CABasicAnimation(keyPath: "transform.rotation.z")
+                turn.fromValue = 0.0
+                turn.toValue = Bool.random() ? 2.0 * Double.pi : -2.0 * Double.pi
+                turn.duration = Double.random(in: 10.0 ... 22.0)
+                turn.repeatCount = .infinity
+                turn.timeOffset = phase * turn.duration
+                particle.add(turn, forKey: "turn")
+            }
+        }
+        CATransaction.commit()
+    }
+}
diff --git a/submodules/TelegramUI/Sources/ChatControllerNode.swift b/submodules/TelegramUI/Sources/ChatControllerNode.swift
index 5ebd857ace81e5501dedfc9c80d934fd3eda0fcc..29e23be525980f32078ed7a471bbdf974b9987af 100644
--- a/submodules/TelegramUI/Sources/ChatControllerNode.swift
+++ b/submodules/TelegramUI/Sources/ChatControllerNode.swift
@@ -241,6 +241,9 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
     var historyNode: ChatHistoryListNodeImpl
     var blurredHistoryNode: ASImageNode?
     let historyNodeContainer: HistoryNodeContainer
+    private let aygSnowNode = AYGChatSnowNode()
+    private var aygSettings = AYGCustomizationManager.shared.settings
+    private var aygSettingsObserver: NSObjectProtocol?
     private(set) var loadingNode: ChatLoadingNode
     
     private var isLoadingValue: Bool = false
@@ -1161,6 +1164,9 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
             self.contentContainerNode.contentNode.addSubnode(self.backgroundNode)
         }
         self.contentContainerNode.contentNode.addSubnode(self.historyNodeContainer)
+        if !isChatPreview && self.ownsBackgroundNode {
+            self.contentContainerNode.contentNode.addSubnode(self.aygSnowNode)
+        }
         
         self.contentContainerNode.contentNode.addSubnode(self.messageTransitionNode)
         
@@ -1342,6 +1348,9 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
     }
     
     deinit {
+        if let observer = self.aygSettingsObserver {
+            NotificationCenter.default.removeObserver(observer)
+        }
         self.companionSettingsDisposable?.dispose()
         self.interactiveEmojisDisposable?.dispose()
         self.openStickersDisposable?.dispose()
@@ -1351,9 +1360,36 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
         self.loadMoreSearchResultsDisposable?.dispose()
     }
     
+    private func updateAygAppearance() {
+        let previous = self.aygSettings
+        let current = AYGCustomizationManager.shared.settings
+        self.aygSettings = current
+        self.aygSnowNode.setSnowEnabled(current.snowEnabled)
+        if previous.personalColorSaturation != current.personalColorSaturation ||
+            previous.deletedMark != current.deletedMark ||
+            previous.deletedMarkColor != current.deletedMarkColor ||
+            previous.semiTransparentDeletedMessages != current.semiTransparentDeletedMessages {
+            // Collect first. A message update can change the set of visible nodes.
+            var ids: [MessageId] = []
+            self.historyNode.forEachVisibleMessageItemNode { node in
+                if let id = node.item?.message.id {
+                    ids.append(id)
+                }
+            }
+            for id in ids {
+                self.historyNode.requestMessageUpdate(id)
+            }
+        }
+    }
+
     override func didLoad() {
         super.didLoad()
-        
+
+        self.aygSettingsObserver = NotificationCenter.default.addObserver(forName: AYGCustomizationManager.settingsChangedNotification, object: nil, queue: .main) { [weak self] _ in
+            self?.updateAygAppearance()
+        }
+        self.updateAygAppearance()
+
         let recognizer = WindowPanRecognizer(target: nil, action: nil)
         recognizer.cancelsTouchesInView = false
         recognizer.delaysTouchesBegan = false
@@ -2754,6 +2790,15 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
             inputPanelsHeight += inputPanelSize!.height
         }
         
+        if self.aygSnowNode.supernode != nil {
+            let top = max(0.0, navigationBarHeight - wrappingInsets.top)
+            let bottom = min(contentBounds.height, (inputPanelFrame?.minY ?? (layout.size.height - insets.bottom)) - wrappingInsets.top)
+            let snowFrame = CGRect(x: 0.0, y: top, width: contentBounds.width, height: max(0.0, bottom - top))
+            transition.updateFrame(node: self.aygSnowNode, frame: snowFrame)
+            // Clip for the keyboard without restarting trajectories on each keyboard frame.
+            self.aygSnowNode.updateField(size: CGSize(width: contentBounds.width, height: max(0.0, contentBounds.height - top)))
+        }
+
         if self.secondaryInputPanelNode != nil {
             secondaryInputPanelFrame = CGRect(origin: CGPoint(x: 0.0, y: layout.size.height - insets.bottom - bottomOverflowOffset - inputPanelsHeight - 8.0 - secondaryInputPanelSize!.height - 8.0), size: CGSize(width: layout.size.width, height: secondaryInputPanelSize!.height))
             if self.dismissedAsOverlay {
'''


SNOW_DELTA = r'''diff --git a/submodules/TelegramUI/Sources/AYGChatSnowNode.swift b/submodules/TelegramUI/Sources/AYGChatSnowNode.swift
index 7f2464e2834e94702d1436074e7f3dc5327a2137..7f41c876a12e8bd5938362d4c53d71a471aa9545 100644
--- a/submodules/TelegramUI/Sources/AYGChatSnowNode.swift
+++ b/submodules/TelegramUI/Sources/AYGChatSnowNode.swift
@@ -3,15 +3,101 @@ import UIKit
 import QuartzCore
 import AsyncDisplayKit
 
-// One layer per flake, sharing a single texture. Core Animation handles each
-// trajectory without a display link, an event target, or redraws while scrolling.
+// The wind carries flakes down and to the right. Intersect the entire line
+// with the padded wallpaper so even flakes entering from the left loop offscreen.
+private struct AYGSnowFlight {
+    let start: CGPoint
+    let end: CGPoint
+    let duration: Double
+    let initialRate: Double
+    var offset: Double
+
+    init(size: CGSize, through point: CGPoint, drift: CGFloat, speed: Double) {
+        let margin: CGFloat = 9.0
+        let up = max(0.0, min(point.y + margin, (point.x + margin) / drift))
+        let down = max(0.0, min(size.height + margin - point.y, (size.width + margin - point.x) / drift))
+        self.start = CGPoint(x: point.x - up * drift, y: point.y - up)
+        self.end = CGPoint(x: point.x + down * drift, y: point.y + down)
+        let distance = Double(up + down)
+        let acceleration = 0.72
+        let entrySpeed = sqrt(speed * speed + 2.0 * acceleration * Double(max(0.0, self.start.y + margin)))
+        func travelTime(_ height: Double) -> Double {
+            return 2.0 * height / (entrySpeed + sqrt(entrySpeed * entrySpeed + 2.0 * acceleration * height))
+        }
+        self.duration = travelTime(distance)
+        self.initialRate = entrySpeed * self.duration / distance
+        self.offset = travelTime(Double(up))
+    }
+
+    // Equivalent to the timing curve below. Saving the actual model position
+    // keeps the switcher snapshot intact even if iOS discards CA animations.
+    var position: CGPoint {
+        let t = self.offset / self.duration
+        let progress = CGFloat(t * (self.initialRate + (1.0 - self.initialRate) * t))
+        return CGPoint(x: self.start.x + (self.end.x - self.start.x) * progress,
+                       y: self.start.y + (self.end.y - self.start.y) * progress)
+    }
+
+    mutating func advance(by elapsed: Double) {
+        self.offset = (self.offset + elapsed).truncatingRemainder(dividingBy: self.duration)
+    }
+}
+
 final class AYGChatSnowNode: ASDisplayNode {
+    private final class Flake {
+        let layer = CALayer()
+        let drift = CGFloat.random(in: 0.31 ... 0.38)
+        let speed = Double.random(in: 10.0 ... 25.0)
+        var flight: AYGSnowFlight
+
+        init(size: CGSize, point: CGPoint, diameter: CGFloat, texture: CGImage?) {
+            self.flight = AYGSnowFlight(size: size, through: point, drift: self.drift, speed: self.speed)
+            self.layer.bounds = CGRect(x: 0.0, y: 0.0, width: diameter, height: diameter)
+            self.layer.contents = texture
+            self.layer.minificationFilter = .trilinear
+            self.layer.opacity = Float.random(in: 0.49 ... 0.56)
+            self.layer.setAffineTransform(CGAffineTransform(rotationAngle: .random(in: 0.0 ... .pi / 3.0)))
+            self.layer.position = point
+        }
+
+        func resize(from old: CGSize, to size: CGSize) {
+            let p = self.layer.position
+            let point = CGPoint(x: min(size.width, max(0.0, p.x * size.width / old.width)),
+                                y: min(size.height, max(0.0, p.y * size.height / old.height)))
+            self.flight = AYGSnowFlight(size: size, through: point, drift: self.drift, speed: self.speed)
+            self.layer.position = point
+        }
+
+        func start(at time: Double, frameRate: Float) {
+            let animation = CABasicAnimation(keyPath: "position")
+            animation.fromValue = NSValue(cgPoint: self.flight.start)
+            animation.toValue = NSValue(cgPoint: self.flight.end)
+            animation.duration = self.flight.duration
+            animation.beginTime = time - self.flight.offset
+            animation.repeatCount = .infinity
+            // A quadratic fall, expressed as a cubic with a linear time axis.
+            let k = Float(self.flight.initialRate)
+            animation.timingFunction = CAMediaTimingFunction(controlPoints: 1.0 / 3.0, k / 3.0, 2.0 / 3.0, (1.0 + k) / 3.0)
+            if #available(iOS 15.0, *) {
+                animation.preferredFrameRateRange = CAFrameRateRange(minimum: 30.0, maximum: frameRate, preferred: frameRate)
+            }
+            self.layer.add(animation, forKey: "snow")
+        }
+
+        func pause(after elapsed: Double) {
+            self.flight.advance(by: elapsed)
+            self.layer.position = self.flight.position
+            self.layer.removeAnimation(forKey: "snow")
+        }
+    }
+
     private var fieldSize: CGSize = .zero
     private var renderedSize: CGSize = .zero
     private var onScreen = false
-    private var appActive = true
+    private var inBackground = false
     private var enabled = false
-    private var particles: [CALayer] = []
+    private var startedAt: Double?
+    private var flakes: [Flake] = []
 
     override init() {
         super.init()
@@ -22,8 +108,10 @@ final class AYGChatSnowNode: ASDisplayNode {
 
     override func didLoad() {
         super.didLoad()
-        NotificationCenter.default.addObserver(self, selector: #selector(self.resumeSnow(_:)), name: UIApplication.didBecomeActiveNotification, object: nil)
-        NotificationCenter.default.addObserver(self, selector: #selector(self.suspendSnow(_:)), name: UIApplication.willResignActiveNotification, object: nil)
+        // Keep animating during interactive Home gestures. Freeze only once
+        // the application has actually entered the background.
+        NotificationCenter.default.addObserver(self, selector: #selector(self.resumeSnow(_:)), name: UIApplication.willEnterForegroundNotification, object: nil)
+        NotificationCenter.default.addObserver(self, selector: #selector(self.suspendSnow(_:)), name: UIApplication.didEnterBackgroundNotification, object: nil)
     }
 
     deinit {
@@ -43,21 +131,23 @@ final class AYGChatSnowNode: ASDisplayNode {
     }
 
     @objc private func resumeSnow(_ notification: Notification) {
-        self.appActive = true
+        self.inBackground = false
         self.updateParticles()
     }
 
     @objc private func suspendSnow(_ notification: Notification) {
-        self.appActive = false
+        self.inBackground = true
         self.updateParticles()
     }
 
     func setSnowEnabled(_ value: Bool) {
+        guard self.enabled != value else { return }
         self.enabled = value
         self.updateParticles()
     }
 
     func updateField(size: CGSize) {
+        guard size != self.fieldSize, size.width > 0.0, size.height > 0.0 else { return }
         self.fieldSize = size
         self.updateParticles()
     }
@@ -69,14 +159,11 @@ final class AYGChatSnowNode: ASDisplayNode {
             context.translateBy(x: 7.0, y: 7.0)
             context.setStrokeColor(UIColor.white.cgColor)
             context.setLineCap(.round)
-            context.setLineJoin(.round)
-            context.setLineWidth(1.35)
-            for _ in 0 ..< 6 {
-                context.move(to: .zero)
-                context.addLine(to: CGPoint(x: 0.0, y: -6.0))
-                context.move(to: CGPoint(x: -1.65, y: -4.85))
-                context.addLine(to: CGPoint(x: 0.0, y: -3.1))
-                context.addLine(to: CGPoint(x: 1.65, y: -4.85))
+            // Solid centres and rounded arms stay legible even at 2-3 pt.
+            context.setLineWidth(3.2)
+            for _ in 0 ..< 3 {
+                context.move(to: CGPoint(x: 0.0, y: -5.2))
+                context.addLine(to: CGPoint(x: 0.0, y: 5.2))
                 context.rotate(by: .pi / 3.0)
             }
             context.strokePath()
@@ -84,68 +171,63 @@ final class AYGChatSnowNode: ASDisplayNode {
     }()
 
     private func updateParticles() {
-        let size = self.enabled && self.appActive && self.onScreen ? self.fieldSize : CGSize.zero
-        guard size != self.renderedSize else { return }
-        self.renderedSize = size
-        for particle in self.particles {
-            particle.removeFromSuperlayer()
-        }
-        self.particles.removeAll(keepingCapacity: true)
-        guard size.width > 0.0, size.height > 0.0 else { return }
-        let count = min(165, max(1, Int((size.width * size.height / 3900.0).rounded())))
+        guard self.enabled || !self.flakes.isEmpty else { return }
+        let running = self.enabled && self.onScreen && !self.inBackground && self.fieldSize != .zero
+        guard running || !self.flakes.isEmpty else { return }
+        let now = self.layer.convertTime(CACurrentMediaTime(), from: nil)
         CATransaction.begin()
         CATransaction.setDisableActions(true)
-        for index in 0 ..< count {
-            let distant = index % 3 == 0
-            let diameter: CGFloat = distant ? .random(in: 1.0 ... 2.4) : .random(in: 4.0 ... 11.5)
-            let particle = CALayer()
-            particle.bounds = CGRect(x: 0, y: 0, width: diameter, height: diameter)
-            if distant {
-                particle.backgroundColor = UIColor.white.cgColor
-                particle.cornerRadius = diameter * 0.5
-            } else {
-                particle.contents = AYGChatSnowNode.crystal
-                particle.minificationFilter = .trilinear
+        defer { CATransaction.commit() }
+
+        if !self.enabled {
+            for flake in self.flakes {
+                flake.layer.removeFromSuperlayer()
+            }
+            self.flakes.removeAll()
+            self.startedAt = nil
+            self.renderedSize = .zero
+            return
+        }
+
+        if let startedAt = self.startedAt {
+            guard !running || self.renderedSize != self.fieldSize else { return }
+            for flake in self.flakes {
+                flake.pause(after: max(0.0, now - startedAt))
+            }
+            self.startedAt = nil
+        }
+        guard running else { return }
+
+        let size = self.fieldSize
+        if size != self.renderedSize {
+            let count = min(340, max(1, Int((size.width * size.height / 2200.0).rounded())))
+            if self.flakes.count > count {
+                // Keep all height bands represented when shrinking the window.
+                self.flakes.shuffle()
             }
-            particle.opacity = Float.random(in: 0.30 ... 0.68)
-            let x = CGFloat.random(in: 0.0 ... size.width)
-            particle.position = CGPoint(x: x, y: -10.0)
-            self.layer.addSublayer(particle)
-            self.particles.append(particle)
-
-            let speed = 16.0 + 2.75 * diameter + CGFloat.random(in: 0.0 ... 11.0)
-            let duration = Double((size.height + 20.0) / speed)
-            // Stratifying the initial phase fills the viewport on the first frame.
-            let phase = (Double(index) + Double.random(in: 0.0 ..< 1.0)) / Double(count)
-            let fall = CABasicAnimation(keyPath: "position.y")
-            fall.fromValue = -10.0
-            fall.toValue = size.height + 10.0
-            fall.duration = duration
-            fall.repeatCount = .infinity
-            fall.timeOffset = phase * duration
-            particle.add(fall, forKey: "fall")
-
-            let sway = CABasicAnimation(keyPath: "position.x")
-            let drift = CGFloat.random(in: 4.0 ... 22.0)
-            sway.fromValue = x - drift
-            sway.toValue = x + drift
-            sway.duration = Double.random(in: 2.4 ... 5.2)
-            sway.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
-            sway.autoreverses = true
-            sway.repeatCount = .infinity
-            sway.timeOffset = Double.random(in: 0.0 ... 10.0)
-            particle.add(sway, forKey: "sway")
-
-            if !distant {
-                let turn = CABasicAnimation(keyPath: "transform.rotation.z")
-                turn.fromValue = 0.0
-                turn.toValue = Bool.random() ? 2.0 * Double.pi : -2.0 * Double.pi
-                turn.duration = Double.random(in: 10.0 ... 22.0)
-                turn.repeatCount = .infinity
-                turn.timeOffset = phase * turn.duration
-                particle.add(turn, forKey: "turn")
+            while self.flakes.count > count {
+                self.flakes.removeLast().layer.removeFromSuperlayer()
             }
+            for flake in self.flakes {
+                flake.resize(from: self.renderedSize, to: size)
+            }
+            let additional = count - self.flakes.count
+            for index in 0 ..< additional {
+                let fraction = (CGFloat(index) + CGFloat.random(in: 0.0 ..< 1.0)) / CGFloat(additional)
+                let point = CGPoint(x: CGFloat.random(in: 0.0 ... size.width), y: fraction * size.height)
+                let depth = CGFloat.random(in: 0.0 ... 1.0)
+                let diameter = 1.75 + 9.9 * depth * (0.3 + 0.7 * depth)
+                let flake = Flake(size: size, point: point, diameter: diameter, texture: Self.crystal)
+                self.layer.addSublayer(flake.layer)
+                self.flakes.append(flake)
+            }
+            self.renderedSize = size
+        }
+
+        let frameRate = max(60.0, Float(self.view.window?.screen.maximumFramesPerSecond ?? 60))
+        self.startedAt = now
+        for flake in self.flakes {
+            flake.start(at: now, frameRate: frameRate)
         }
-        CATransaction.commit()
     }
 }
diff --git a/submodules/TelegramUI/Sources/ChatControllerNode.swift b/submodules/TelegramUI/Sources/ChatControllerNode.swift
index 29e23be525980f32078ed7a471bbdf974b9987af..a5ac6be2899cdf8cbb423ea5384229062e24b322 100644
--- a/submodules/TelegramUI/Sources/ChatControllerNode.swift
+++ b/submodules/TelegramUI/Sources/ChatControllerNode.swift
@@ -1163,10 +1163,10 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
         if self.ownsBackgroundNode {
             self.contentContainerNode.contentNode.addSubnode(self.backgroundNode)
         }
-        self.contentContainerNode.contentNode.addSubnode(self.historyNodeContainer)
         if !isChatPreview && self.ownsBackgroundNode {
             self.contentContainerNode.contentNode.addSubnode(self.aygSnowNode)
         }
+        self.contentContainerNode.contentNode.addSubnode(self.historyNodeContainer)
         
         self.contentContainerNode.contentNode.addSubnode(self.messageTransitionNode)
         
@@ -1738,6 +1738,9 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
                 containerNode.cornerRadius = 26.0
                 if self.ownsBackgroundNode {
                     containerNode.addSubnode(self.backgroundNode)
+                    if self.aygSnowNode.supernode != nil {
+                        containerNode.addSubnode(self.aygSnowNode)
+                    }
                 }
                 containerNode.addSubnode(self.historyNodeContainer)
                 self.contentContainerNode.isHidden = true
@@ -1780,6 +1783,9 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
                 if self.ownsBackgroundNode {
                     self.contentContainerNode.contentNode.insertSubnode(self.backgroundNode, at: 0)
                     self.contentContainerNode.contentNode.insertSubnode(self.historyNodeContainer, aboveSubnode: self.backgroundNode)
+                    if self.aygSnowNode.supernode != nil {
+                        self.contentContainerNode.contentNode.insertSubnode(self.aygSnowNode, aboveSubnode: self.backgroundNode)
+                    }
                 } else {
                     self.contentContainerNode.contentNode.insertSubnode(self.historyNodeContainer, at: 0)
                 }
@@ -2514,6 +2520,11 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
         
         if self.ownsBackgroundNode {
             transition.updateFrame(node: self.backgroundNode, frame: wallpaperBounds)
+            if self.aygSnowNode.supernode != nil {
+                // Match the wallpaper, including the translucent header and composer.
+                transition.updateFrame(node: self.aygSnowNode, frame: wallpaperBounds)
+                self.aygSnowNode.updateField(size: wallpaperBounds.size)
+            }
 
             // Outside the chat screen (a profile pane, hashtag search, an overlay) the history covers only part of the
             // window, and a context menu lifts a message preview out of it: past a portal source the size of the
@@ -2790,15 +2801,6 @@ class ChatControllerNode: ASDisplayNode, ASScrollViewDelegate {
             inputPanelsHeight += inputPanelSize!.height
         }
         
-        if self.aygSnowNode.supernode != nil {
-            let top = max(0.0, navigationBarHeight - wrappingInsets.top)
-            let bottom = min(contentBounds.height, (inputPanelFrame?.minY ?? (layout.size.height - insets.bottom)) - wrappingInsets.top)
-            let snowFrame = CGRect(x: 0.0, y: top, width: contentBounds.width, height: max(0.0, bottom - top))
-            transition.updateFrame(node: self.aygSnowNode, frame: snowFrame)
-            // Clip for the keyboard without restarting trajectories on each keyboard frame.
-            self.aygSnowNode.updateField(size: CGSize(width: contentBounds.width, height: max(0.0, contentBounds.height - top)))
-        }
-
         if self.secondaryInputPanelNode != nil {
             secondaryInputPanelFrame = CGRect(origin: CGPoint(x: 0.0, y: layout.size.height - insets.bottom - bottomOverflowOffset - inputPanelsHeight - 8.0 - secondaryInputPanelSize!.height - 8.0), size: CGSize(width: layout.size.width, height: secondaryInputPanelSize!.height))
             if self.dismissedAsOverlay {
'''


def apply_patch():
    require(sha(PATCH) == PATCH_HASH, "Повреждён патч. Распакуйте исходный ZIP заново.")
    require(git("rev-parse", "HEAD^{tree}") == BASE_TREE, "Неподходящая исходная ревизия.")
    run("git", "diff", "--quiet", "--ignore-submodules=none")
    tree = git("write-tree")
    if tree == BASE_TREE:
        run("git", "apply", "--index", "--check", "--whitespace=error-all", PATCH)
        run("git", "apply", "--index", "--whitespace=error-all", PATCH)
    if git("write-tree") == PATCH_TREE:
        update_chat_preview()
    if git("write-tree") == PREVIEW_TREE:
        subprocess.run(["git", "apply", "--index", "--whitespace=error-all", "-"],
                       cwd=PROJECT, input=BOOT_DELTA.encode("utf-8"), check=True)
    if git("write-tree") == STARTUP_TREE:
        subprocess.run(["git", "apply", "--index", "--whitespace=error-all", "-"],
                       cwd=PROJECT, input=SIRI_DELTA.encode("utf-8"), check=True)
    if git("write-tree") == SIRI_TREE:
        subprocess.run(["git", "apply", "--index", "--whitespace=error-all", "-"],
                       cwd=PROJECT, input=BRAND_DELTA.encode("utf-8"), check=True)
    if git("write-tree") == BRAND_TREE:
        subprocess.run(["git", "apply", "--index", "--whitespace=error-all", "-"],
                       cwd=PROJECT, input=CUSTOM_DELTA.encode("utf-8"), check=True)
    if git("write-tree") == CUSTOM_TREE:
        subprocess.run(["git", "apply", "--index", "--whitespace=error-all", "-"],
                       cwd=PROJECT, input=SNOW_DELTA.encode("utf-8"), check=True)
    require(git("write-tree") == FINAL_TREE, "Индекс отличается от проверенного проекта. Локальные изменения сохранены.")
    delegate = (PROJECT / "submodules/TelegramUI/Sources/AppDelegate.swift").read_text()
    require("INPreferences." not in delegate, "Обнаружена проверка Siri в AyuGram.")
    print("AyuGram: Siri authorization calls removed", flush=True)
    print("AyuGram: private storage, startup errors only", flush=True)
    print("AyuGramUI: chat preview matches Telegram 13.5 (EngineMessage + activateGiftMessageInput)", flush=True)


def checkout():
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    if not PROJECT.exists():
        run("git", "clone", "--single-branch", "--branch", "release-13.5", "--depth", "1",
            "--config", "core.autocrlf=false", ORIGIN, PROJECT, cwd=ROOT)
    require((PROJECT / ".git").is_dir(), "Папка Telegram-iOS уже занята. Используйте пустую папку для сборки.")
    require(git("rev-parse", "HEAD") == COMMIT, "Тег Telegram не совпадает с проверенным коммитом.")
    require(git("remote", "get-url", "origin") == ORIGIN, "Неожиданный источник Telegram-iOS.")
    apply_patch()
    require(not git("ls-files", "--others", "--exclude-standard"), "В проекте появились посторонние файлы.")


def submodules():
    if not (PROJECT / ".git" / "ayg-deps-ready").is_file():
        run("git", "submodule", "update", "--init", "--recursive", "--depth", "1", "--jobs", "4")
    lines = run("git", "submodule", "status", "--recursive", read=True).splitlines()
    require(len(lines) >= 14 and all(not row.startswith(("-", "+", "U")) for row in lines),
            "Версии зависимостей не совпадают.")
    (PROJECT / ".git" / "ayg-deps-ready").write_text(COMMIT + "\n")


def png_size(blob):
    require(blob[:8] == b"\x89PNG\r\n\x1a\n", "Ожидался файл PNG.")
    pos = 8
    while pos + 16 <= len(blob):
        length, kind = struct.unpack_from(">I4s", blob, pos)
        if kind == b"IHDR":
            return struct.unpack_from(">II", blob, pos + 8)
        pos += 12 + length
    raise RuntimeError("В PNG отсутствует IHDR.")


def check_sources():
    folder = PROJECT / "Telegram/Telegram-iOS"
    require(json.loads((PROJECT / "versions.json").read_text())["app"] == "13.5", "Неверная версия.")
    require(sha(folder / "AYGAppIcon.icon/Assets/AYGLogo.png") ==
            "17e9f58d20b4563b95010f7549c41e221a19affa42f38147416cd9c9c5bade63", "Изменился логотип.")
    require(sha(folder / "AYGAppIcon.icon/icon.json") ==
            "425ca45c330b0128634a2b3ec86624669ee9c41efc0bc757327b2b61d6a99e37", "Изменился стиль иконки.")
    swift = (PROJECT / "submodules/TelegramCore/Sources/XTGShared/XTGBrand.swift").read_text()
    build = (PROJECT / "Telegram/BUILD").read_text()
    for name in ICON_KEYS:
        if name != "AYGIcon":
            require(('"' + name + '"') in swift and ('"' + name + '"') in build, "Иконка не зарегистрирована " + name)
        directory = folder / (name + ".alticon")
        for suffix, size in SIZES.items():
            path = directory / (name[:-4] + suffix + ".png")
            require(png_size(path.read_bytes()) == (size, size), str(path))
    locales = list((folder / "AYGLocales").glob("*.json"))
    require(len(locales) == 23 and all(isinstance(json.loads(p.read_bytes()), dict) for p in locales),
            "Проверьте переводы AyuGram.")
    locale_keys = {"AYGBroom", "AYGSnow", "AYGPersonalColors", "AYGSaturation", "AYGSaturationInfo", "AYGSaturationExample"}
    for language in ("ru", "en", "uk"):
        require(locale_keys.issubset(json.loads((folder / "AYGLocales" / (language + ".json")).read_bytes())),
                "Отсутствуют строки кастомизации " + language)
    print("AyuGram · 🧹 · Снег · Персональные цвета · kiqta", flush=True)
    print("AyuGram 13.5 · 13 иконок · 104 PNG · 23 локализации", flush=True)


def swift_checks():
    swift = shutil.which("swiftc")
    require(swift, "Нужен swiftc из Xcode.")
    paths = git("diff", "--cached", "--name-only", "--diff-filter=AM", "-z", "--", "*.swift").strip("\0").split("\0")
    for path in paths:
        require(path and (PROJECT / path).is_file(), "Отсутствует " + path)
    tool = "build-system/AYGRenderAndroidIcon.swift"
    paths.remove(tool)
    run(swift, "-frontend", "-parse", tool)
    for start in range(0, len(paths), 25):
        run(swift, "-frontend", "-parse", "-target", "arm64-apple-ios15.0", "-D", "AYUGRAM",
            *paths[start:start + 25])
    d = PROJECT / "submodules/TelegramCore/Sources"
    with tempfile.TemporaryDirectory() as tmp:
        main = Path(tmp) / "main.swift"
        binary = Path(tmp) / "check"
        main.write_text((ROOT / "Models.swift").read_text(encoding="utf-8") + r"""
let legacyPrefs = try JSONDecoder().decode(AYGCustomizationSettings.self, from: Data(#"{"deletedMark":3,"deletedMarkColor":2}"#.utf8))
precondition(legacyPrefs.deletedMark == .eyeCrossed && legacyPrefs.deletedMarkColor == 2)
precondition(!legacyPrefs.snowEnabled && legacyPrefs.personalColorSaturation == 100)
let snowPrefs = AYGCustomizationSettings(deletedMark: .broom, snowEnabled: true, personalColorSaturation: 0)
let savedPrefs = try JSONEncoder().encode(snowPrefs)
let decodedPrefs = try JSONDecoder().decode(AYGCustomizationSettings.self, from: savedPrefs)
precondition(decodedPrefs == snowPrefs && decodedPrefs.deletedMark.rawValue == 4)
precondition(AYGCustomizationSettings(personalColorSaturation: 110).personalColorSaturation == 100)
precondition(AYGCustomizationSettings(personalColorSaturation: -5).personalColorSaturation == 0)
""", encoding="utf-8")
        run(swift, "-warnings-as-errors", "-D", "AYUGRAM", d / "XTGShared/XTGBrand.swift",
            d / "AYGCustomization/AYGCustomizationSettings.swift", d / "AYGAccounts/AYGAccountLimit.swift",
            d / "AYGForwarding/AYGForwardingSettings.swift", main, "-o", binary)
        run(binary)
    print("Синтаксис Swift проверен в", len(paths) + 1, "файлах.", flush=True)


def verify_ipa(path, bundle=None, number=None, signed=False):
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None, "Ошибка CRC в архиве.")
        files = set(z.namelist())
        apps = [s for s in files if re.fullmatch(r"Payload/[^/]+\.app/Info.plist", s)]
        require(len(apps) == 1, "В IPA должен быть один основной пакет.")
        prefix = apps[0][:-len("Info.plist")]
        info = plistlib.loads(z.read(apps[0]))
        require(info["CFBundleShortVersionString"] == "13.5", "Ожидался AyuGram 13.5.")
        require(info["CFBundleDisplayName"] == "AyuGram" and info["CFBundleName"] == "AyuGram", "Неверное имя приложения.")
        require(info["MinimumOSVersion"] == "15.0", "Изменилась минимальная версия iOS.")
        if bundle:
            require(info["CFBundleIdentifier"] == bundle, "Неверный Bundle ID.")
        if number:
            require(str(info["CFBundleVersion"]) == str(number), "Неверный номер сборки.")
        with z.open(prefix + info["CFBundleExecutable"]) as stream:
            require(stream.read(8) == bytes.fromhex("cffaedfe0c000001"), "Нужен Mach-O arm64.")
        for family in ["CFBundleIcons", "CFBundleIcons~ipad"]:
            icons = info[family]
            require(icons["CFBundlePrimaryIcon"].get("CFBundleIconName") == "AYGAppIcon", "Другая основная иконка.")
            alternate = icons["CFBundleAlternateIcons"]
            require(set(ICON_KEYS).issubset(alternate), "В Info.plist нет части иконок.")
            for key in ICON_KEYS:
                require(key in alternate[key]["CFBundleIconFiles"], "Не найдены ресурсы " + key)
        for key in ICON_KEYS:
            for suffix, size in SIZES.items():
                filename = prefix + key[:-4] + suffix + ".png"
                require(png_size(z.read(filename)) == (size, size), filename)
        for loc in ("en", "ru"):
            require(prefix + "Telegram-iOS/AYGLocales/" + loc + ".json" in files, "Отсутствует перевод " + loc)
        plugins = {plistlib.loads(z.read(s))["CFBundleIdentifier"] for s in files
                   if re.fullmatch(re.escape(prefix) + r"PlugIns/[^/]+\.appex/Info.plist", s)}
        require({info["CFBundleIdentifier"] + "." + e for e in EXTENSIONS}.issubset(plugins),
                "В IPA отсутствуют расширения исходной версии.")
        if signed:
            require(prefix + "embedded.mobileprovision" in files and prefix + "_CodeSignature/CodeResources" in files,
                    "В архиве отсутствуют профиль или подпись.")
    print("Проверены состав и версия IPA. SHA-256", sha(path), flush=True)


def secret(name):
    value = os.environ.pop(name, "").strip()
    if not value and sys.stdin.isatty():
        value = getpass.getpass(name + " (ввод скрыт) ").strip()
    require(value, "Укажите " + name + " в настройках секретов сборки.")
    return value


@contextmanager
def ios_profile_rules(signed):
    """Adapt only the pinned unsigned ARM64 build. Restore rules after Bazel exits."""
    if signed:
        yield
        return
    rules = PROJECT / "build-system/bazel-rules/rules_apple/apple/internal/ios_rules.bzl"
    require(sha(rules) == "b6776b1c10a2c965f01259dd95ebe1b045afc5e22b3446b8ae81d44f11c3a7da",
            "Неожиданная версия ios_rules.bzl. Проверьте подмодуль rules_apple.")
    original = rules.read_bytes()
    text = original.decode("utf-8")
    # This version schedules a profile symlink even when code signing is disabled.
    old = """    if platform_prerequisites.platform.is_device:
        processor_partials.append(
            partials.provisioning_profile_partial(
                actions = actions,
                profile_artifact = provisioning_profile,"""
    new = old.replace("is_device:", 'is_device and (provisioning_profile or "disable_legacy_signing" not in features):')
    for rule in ("_ios_application_impl", "_ios_extension_impl"):
        start = text.index("def " + rule + "(ctx):")
        end = text.index("\ndef ", start)
        body = text[start:end]
        require(body.count(old) == 1, "Не найдена регистрация профиля для " + rule)
        text = text[:start] + body.replace(old, new) + text[end:]
    print("Unsigned IPA: skip missing profile for app and extensions (rules_apple 485016e).", flush=True)
    try:
        rules.write_bytes(text.encode("utf-8"))
        yield
    finally:
        rules.write_bytes(original)


def telegram_credentials():
    api_id = secret("TELEGRAM_API_ID")
    api_hash = secret("TELEGRAM_API_HASH").lower()
    require(re.fullmatch(r"[1-9][0-9]{0,9}", api_id) and 0 < int(api_id) < 2**31,
            "Проверьте TELEGRAM_API_ID. Нужен числовой App api_id.")
    require(re.fullmatch(r"[0-9a-f]{32}", api_hash),
            "Проверьте TELEGRAM_API_HASH. Нужен App api_hash из 32 символов.")
    fingerprint = hashlib.sha256((api_id + ":" + api_hash).encode("ascii")).hexdigest()
    expected = os.environ.pop("TELEGRAM_PAIR_SHA256", "").strip().lower()
    if not expected and not os.getenv("GITHUB_ACTIONS"):
        expected = fingerprint
    require(hmac.compare_digest(fingerprint, expected),
            "Пара Telegram API не совпала. Обновите TELEGRAM_API_ID и TELEGRAM_API_HASH в Secrets → Actions.")
    print("AyuGram · Параметры Telegram API приняты.", flush=True)
    return api_id, api_hash


def compile_ipa(args, credentials):
    signed = args.signing is not None
    output = ROOT / "output" / ("AyuGram-13.5.ipa" if signed else "AyuGram-13.5-unsigned.ipa")
    require(not output.exists(), "Сохраните предыдущую сборку отдельно. Файл уже существует " + str(output))
    bundle = args.bundle
    require(bundle == "org.ayugram.ayustart", "Для диагностики нужен отдельный Bundle ID.")
    team = args.team if signed else "0000000000"
    if signed:
        require(re.fullmatch(r"[A-Z0-9]{10}", team or ""), "Укажите --team из профилей подписи.")
        require((args.signing / "profiles").is_dir(), "Нет каталога profiles с профилями подписи.")
    require(re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", bundle), "Некорректный Bundle ID.")
    api_id, api_hash = credentials
    conf = dict(bundle_id=bundle, api_id=api_id, api_hash=api_hash, team_id=team, is_internal_build="false",
                is_appstore_build="false", appstore_id="0", app_specific_url_scheme="tg",
                premium_iap_product_id="", enable_siri=False, enable_icloud=False)
    run("bash", "build-system/XTGXcodeConfig.sh")
    signing = ["--codesigningInformationPath", args.signing.resolve()] if signed else ["--xcodeManagedCodesigning", "--aygUnsigned"]
    with ios_profile_rules(signed), tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "configuration.json"
        path.write_text(json.dumps(conf))
        run(sys.executable, "-u", "build-system/Make/Make.py", "build", "--configurationPath", path, *signing,
            "--flavor", "ayu", "--buildNumber", str(args.number), "--configuration", "release_arm64")
    ipa = PROJECT / "bazel-bin/Telegram/Telegram.ipa"
    verify_ipa(ipa, bundle, args.number, signed)
    output.parent.mkdir(exist_ok=True)
    with ipa.open("rb") as source, output.open("xb") as dest:
        shutil.copyfileobj(source, dest)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sources", action="store_true", help="Prepare only the source tree")
    mode.add_argument("--prepare", action="store_true", help="Prepare dependencies and run checks")
    mode.add_argument("--verify", type=Path, help="Check an existing IPA without installing it")
    parser.add_argument("--number", type=int, default=17)
    parser.add_argument("--bundle", default="org.ayugram.ayustart")
    parser.add_argument("--team", help="Development team ID for a signed build")
    parser.add_argument("--signing", type=Path, help="Folder containing profiles/ for a signed build")
    args = parser.parse_args()
    if args.verify:
        verify_ipa(args.verify)
        return
    credentials = None
    if not (args.sources or args.prepare):
        credentials = telegram_credentials()
    else:
        for name in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH"):
            os.environ.pop(name, None)
    require(args.number > 0, "Номер сборки должен быть положительным.")
    if not args.sources:
        require(platform.system() == "Darwin" and platform.machine() == "arm64", "Для сборки нужны macOS на Apple Silicon и Xcode 27.1.")
        require(run("xcodebuild", "-version", cwd=ROOT, read=True).splitlines()[0] == "Xcode 27.1",
                "Выберите Xcode 27.1 в настройках инструментов разработчика.")
    checkout()
    check_sources()
    if args.sources:
        print(PROJECT)
        return
    submodules()
    if args.prepare or not os.environ.get("GITHUB_ACTIONS"):
        swift_checks()
        run(sys.executable, "build-system/Make/PostboxImportCheck.py")
        run(sys.executable, "build-system/Make/QuickJSImportCheck.py")
        run(sys.executable, "-m", "unittest", "discover", "-s", "build-system/Make/tests")
    if not args.prepare:
        compile_ipa(args, credentials)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError, KeyError, zipfile.BadZipFile) as e:
        sys.exit(str(e))
