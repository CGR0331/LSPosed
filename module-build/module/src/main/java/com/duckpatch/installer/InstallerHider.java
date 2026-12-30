package com.duckpatch.installer;

import android.content.pm.PackageInstaller;
import android.content.pm.PackageInstaller.SessionInfo;
import android.content.pm.PackageInstaller.SessionParams;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage;

/**
 * 在 system_server 的 PackageInstallerService 上屏蔽指定包名。
 *
 * 动机：HMA 只 hook PackageManager 那一族，PackageInstaller 的会话查询是另一条链路，
 * 所以被隐藏的包名会从 createSession / getSessionInfo / getMySessions 漏出去。
 * 这里把服务端的会话入口按包名过滤，调用方拿到的就是「没有这个包」。
 */
public class InstallerHider implements IXposedHookLoadPackage {

    private static final String SERVICE = "com.android.server.pm.PackageInstallerService";

    private static final Set<String> HIDDEN = new LinkedHashSet<>(Arrays.asList(
            "org.frknkrc44.hma_oss",
            "com.sevtinge.hyperceiler"
    ));

    @Override
    public void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) {
        if (!"android".equals(lpparam.packageName)) {
            return;
        }
        hookCreateSession(lpparam);
        hookSessionQueries(lpparam);
    }

    private void hookCreateSession(XC_LoadPackage.LoadPackageParam lpparam) {
        try {
            XposedHelpers.hookAllMethods(SERVICE, lpparam.classLoader, "createSession",
                    new XC_MethodHook() {
                        @Override
                        protected void beforeHookedMethod(MethodHookParam param) {
                            for (Object arg : param.args) {
                                if (!(arg instanceof SessionParams)) {
                                    continue;
                                }
                                String pkg = packageOfSessionParams((SessionParams) arg);
                                if (pkg != null && HIDDEN.contains(pkg)) {
                                    param.setThrowable(notFound(pkg));
                                    return;
                                }
                            }
                        }
                    });
        } catch (Throwable t) {
            XposedBridge.log(t);
        }
    }

    private void hookSessionQueries(XC_LoadPackage.LoadPackageParam lpparam) {
        String[] methods = {
                "getSessionInfo", "getMySessions", "getAllSessions", "getSessions",
                "getStagedSessions", "getActiveSessions"
        };
        for (final String method : methods) {
            try {
                XposedHelpers.hookAllMethods(SERVICE, lpparam.classLoader, method,
                        new XC_MethodHook() {
                            @Override
                            protected void afterHookedMethod(MethodHookParam param) {
                                if (param.getThrowable() != null) {
                                    return;
                                }
                                param.setResult(filter(param.getResult()));
                            }
                        });
            } catch (Throwable t) {
                XposedBridge.log(t);
            }
        }
    }

    private static String packageOfSessionParams(SessionParams params) {
        try {
            return params.getAppPackageName();
        } catch (Throwable t) {
            return null;
        }
    }

    private static Exception notFound(String pkg) {
        Exception e = new android.content.pm.PackageManager.NameNotFoundException(
                pkg + " not found");
        return e;
    }

    private static Object filter(Object value) {
        if (value == null) {
            return null;
        }
        if (value instanceof SessionInfo) {
            return isHidden((SessionInfo) value) ? null : value;
        }
        if (value instanceof List) {
            List<?> src = (List<?>) value;
            List<Object> out = new ArrayList<>(src.size());
            for (Object item : src) {
                if (item instanceof SessionInfo && isHidden((SessionInfo) item)) {
                    continue;
                }
                out.add(item);
            }
            return out;
        }
        return value;
    }

    private static boolean isHidden(SessionInfo info) {
        try {
            String pkg = info.getAppPackageName();
            return pkg != null && HIDDEN.contains(pkg);
        } catch (Throwable t) {
            return false;
        }
    }
}
