package de.robv.android.xposed;

public final class XposedHelpers {
    public static void findAndHookMethod(String className, ClassLoader classLoader,
                                         String methodName, Object... parameterTypesAndCallback) {}
    public static void hookAllMethods(String className, ClassLoader classLoader,
                                      String methodName, XC_MethodHook callback) {}
    public static Object getObjectField(Object obj, String fieldName) { return null; }
    public static String getStringField(Object obj, String fieldName) { return null; }
    public static void setObjectField(Object obj, String fieldName, Object value) {}
    public static Object callMethod(Object obj, String methodName, Object... args) { return null; }
    public static Object callStaticMethod(String className, String methodName, Object... args) { return null; }
}
