import { initializeApp, getApps, type FirebaseApp } from "firebase/app";
import {
  getAuth,
  GoogleAuthProvider,
  RecaptchaVerifier,
  signInWithPhoneNumber,
  signInWithPopup,
  type Auth,
  type ConfirmationResult,
} from "firebase/auth";

const env = (import.meta as any).env || {};

const firebaseConfig = {
  apiKey: env.VITE_FIREBASE_API_KEY || "",
  authDomain: env.VITE_FIREBASE_AUTH_DOMAIN || "",
  projectId: env.VITE_FIREBASE_PROJECT_ID || "",
  appId: env.VITE_FIREBASE_APP_ID || "",
};

export function isFirebasePhoneAuthConfigured(): boolean {
  return Boolean(
    firebaseConfig.apiKey &&
      firebaseConfig.authDomain &&
      firebaseConfig.projectId &&
      firebaseConfig.appId
  );
}

let cachedApp: FirebaseApp | null = null;
let cachedAuth: Auth | null = null;
let recaptchaVerifier: RecaptchaVerifier | null = null;
let pendingConfirmation: ConfirmationResult | null = null;

function getFirebaseAuth(): Auth {
  if (!cachedApp) {
    cachedApp = getApps().length > 0 ? getApps()[0] : initializeApp(firebaseConfig);
  }
  if (!cachedAuth) {
    cachedAuth = getAuth(cachedApp);
  }
  return cachedAuth;
}

export async function sendFirebasePhoneOtp(phone10Digits: string, containerId = "recaptcha-container"): Promise<void> {
  const auth = getFirebaseAuth();
  if (recaptchaVerifier) {
    try {
      recaptchaVerifier.clear();
    } catch {
      // ignore cleanup error
    }
    recaptchaVerifier = null;
  }

  recaptchaVerifier = new RecaptchaVerifier(auth, containerId, {
    size: "invisible",
  });

  pendingConfirmation = await signInWithPhoneNumber(auth, `+91${phone10Digits}`, recaptchaVerifier);
}

export async function confirmFirebasePhoneOtp(otpCode: string): Promise<string> {
  if (!pendingConfirmation) {
    throw new Error("OTP session expired. Please request a new OTP.");
  }
  const credential = await pendingConfirmation.confirm(otpCode);
  return credential.user.getIdToken();
}

export function isFirebaseGoogleAuthConfigured(): boolean {
  return isFirebasePhoneAuthConfigured();
}

export async function signInWithGooglePopup(): Promise<{
  idToken: string;
  email: string;
  displayName: string | null;
}> {
  const auth = getFirebaseAuth();
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  const result = await signInWithPopup(auth, provider);
  const idToken = await result.user.getIdToken();
  return {
    idToken,
    email: result.user.email || "",
    displayName: result.user.displayName || null,
  };
}
