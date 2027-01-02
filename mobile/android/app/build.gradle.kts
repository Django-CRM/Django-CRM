import java.util.Properties
import java.io.FileInputStream
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
    id("com.google.gms.google-services")
    id("com.google.firebase.crashlytics")
}
dependencies {
    // ...
    implementation("com.google.android.material:material:1.12.0")
    // ...
}

val keystoreProperties = Properties()
val keystorePropertiesFile = rootProject.file("key.properties")
if (keystorePropertiesFile.exists()) {
    keystoreProperties.load(FileInputStream(keystorePropertiesFile))
}

android {
    namespace = "io.bottlecrm"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = "28.2.13676358"  // Bumped to satisfy jni plugin requirement

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "io.bottlecrm"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = 28  // Android 9 (API 28)
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName

        // Base64 signature hash of the signing key, for MSAL's Android
        // redirect URI (see AndroidManifest.xml). Empty until a build
        // passes -PMSAL_SIGNATURE_HASH=<hash>; Microsoft sign-in stays
        // off in builds without a client ID anyway.
        manifestPlaceholders["msalSignatureHash"] =
            providers.gradleProperty("MSAL_SIGNATURE_HASH").orElse("").get()

    }

    signingConfigs {
        if (keystorePropertiesFile.exists()) {
            create("release") {
                keyAlias = keystoreProperties["keyAlias"] as String
                keyPassword = keystoreProperties["keyPassword"] as String
                storeFile = keystoreProperties["storeFile"]?.let { file(it) }
                storePassword = keystoreProperties["storePassword"] as String
            }
        }
    }

    buildTypes {
        release {
            signingConfig = if (keystorePropertiesFile.exists())
                signingConfigs.getByName("release")
            else
                signingConfigs.getByName("debug")
        }
        debug {
            // Sign debug builds with the upload key when available, so the
            // SHA-1 matches what's registered in google-services.json and
            // Google Sign-In works on local dev installs.
            if (keystorePropertiesFile.exists()) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }
}

// Replaces the old `android { kotlinOptions { jvmTarget = "..." } }` block,
// KGP 2.4 removed the String-typed jvmTarget in favour of this DSL. Must stay
// in step with compileOptions above (Java 17); AGP hard-fails on a mismatch.
kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

flutter {
    source = "../.."
}
