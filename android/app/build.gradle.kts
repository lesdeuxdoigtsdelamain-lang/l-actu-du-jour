plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
}
// The same reviewed sources drive the server and the offline daily selection.
// Copy only public content, never API/signing configuration or credentials.
val prepareReviewedAssets by tasks.registering(Sync::class) {
    from(rootProject.layout.projectDirectory.dir("../config")) {
        include("hadith-reviewed.json", "portraits-reviewed.json")
    }
    into(layout.buildDirectory.dir("generated/reviewed-assets"))
}
android {
    namespace = "uk.family.actudujour"
    compileSdk = 36
    defaultConfig {
        applicationId = "uk.family.actudujour"
        minSdk = 28
        targetSdk = 36
        versionCode = 6
        versionName = "1.0.5"
        buildConfigField("String", "PAGES_URL", "\"https://lesdeuxdoigtsdelamain-lang.github.io/l-actu-du-jour/v2/\"")
    }
    signingConfigs {
        create("permanent") {
            val keyPath = System.getenv("LADJ_KEYSTORE_PATH")
            if (!keyPath.isNullOrEmpty()) {
                storeFile = file(keyPath)
                storePassword = System.getenv("LADJ_STORE_PASSWORD")
                keyAlias = System.getenv("LADJ_KEY_ALIAS")
                keyPassword = System.getenv("LADJ_KEY_PASSWORD")
            }
        }
    }
    buildTypes {
        debug { applicationIdSuffix = ".debug"; versionNameSuffix = "-debug" }
        release {
            isMinifyEnabled = false
            if (!System.getenv("LADJ_KEYSTORE_PATH").isNullOrEmpty()) signingConfig = signingConfigs.getByName("permanent")
        }
    }
    buildFeatures { compose = true; buildConfig = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    packaging { resources.excludes += "/META-INF/{AL2.0,LGPL2.1}" }
    // Keep the producer task in each provider, so resource/asset merging cannot
    // run before the reviewed content is copied, including parallel CI builds.
    sourceSets.getByName("main").assets.srcDir(prepareReviewedAssets.map { it.destinationDir })
    sourceSets.getByName("test").resources.srcDir(prepareReviewedAssets.map { it.destinationDir })
}
tasks.named("preBuild").configure { dependsOn(prepareReviewedAssets) }
tasks.withType<org.gradle.api.tasks.testing.Test>().configureEach { dependsOn(prepareReviewedAssets) }
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
dependencies {
    implementation(platform("androidx.compose:compose-bom:2025.11.01"))
    implementation("androidx.activity:activity-compose:1.12.0")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.compose.ui:ui-tooling-preview")
    debugImplementation("androidx.compose.ui:ui-tooling")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.9.4")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.4")
    implementation("androidx.work:work-runtime-ktx:2.11.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("io.coil-kt.coil3:coil-compose:3.4.0")
    implementation("io.coil-kt.coil3:coil-network-okhttp:3.4.0")
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.9.0")
    testImplementation("junit:junit:4.13.2")
}
