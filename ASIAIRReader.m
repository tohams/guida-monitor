// Read the two displayed ASIAIR labels once, without activating its window.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#include <unistd.h>

static id attribute(AXUIElementRef element, NSString *name) {
    CFTypeRef value = NULL;
    AXUIElementCopyAttributeValue(element, (__bridge CFStringRef)name, &value);
    return CFBridgingRelease(value);
}

// Keep buttons and static text in accessibility order. Never inspect text
// fields (coordinates, settings, etc.) or depend on window size / screen scale.
static void collect(AXUIElementRef element, NSMutableArray *labels, int depth, int *budget) {
    if (depth > 16 || --*budget < 0) return;
    NSString *role = attribute(element, @"AXRole");
    BOOL button = [role isEqual:@"AXButton"];
    if (button || [role isEqual:@"AXStaticText"]) {
        id text = attribute(element, @"AXDescription");
        if (![text isKindOfClass:NSString.class] || ![text length]) text = attribute(element, @"AXTitle");
        if (!button && (![text isKindOfClass:NSString.class] || ![text length]))
            text = attribute(element, @"AXValue");
        if ([text isKindOfClass:NSString.class] && [text length]) {
            NSString *label = [text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
            [labels addObject:@[button ? @"button" : @"text", label]];
        }
        return;
    }
    if ([role isEqual:@"AXTextField"] || [role isEqual:@"AXTextArea"]) return;
    NSArray *children = attribute(element, @"AXChildren");
    if (![children isKindOfClass:NSArray.class]) return;
    for (id child in children) {
        if (*budget <= 0) break;
        collect((__bridge AXUIElementRef)child, labels, depth + 1, budget);
    }
}

static BOOL matches(NSString *s, NSString *pattern) {
    return [s rangeOfString:pattern options:NSRegularExpressionSearch].location != NSNotFound;
}

static NSDictionary *readings(NSArray<NSArray<NSString *> *> *labels) {
    NSMutableDictionary *result = [NSMutableDictionary dictionary];
    BOOL toolbar = NO, speed = NO;
    NSString *previous = nil;
    for (NSArray<NSString *> *item in labels) {
        NSString *label = item[1];
        if ([item[0] isEqual:@"button"]) {
            NSString *button = label.lowercaseString;
            if ([button hasPrefix:@"nav icon "]) toolbar = YES;
            if ([button isEqual:@"slow"] || [button isEqual:@"fast"]) speed = YES;
            if ([button hasPrefix:@"focuser fine forward"] && speed && previous &&
                matches(previous, @"^[0-9]{1,9}$")) {
                if (result[@"position"]) return @{@"status": @"ambiguous"};
                result[@"position"] = @(previous.integerValue);
            }
            // Neither the clock nor the motor position spans a button. In
            // particular, ignore RGB channel labels inside the histogram.
            previous = nil;
        } else {
            // On the ASIAIR imaging screen the wheel label immediately follows
            // the toolbar clock. Ignore channel labels in histograms or plans.
            if (toolbar && previous && matches(previous, @"^[0-9]{1,2}:[0-9]{2}:[0-9]{2}$")
                && matches(label.uppercaseString, @"^(L|R|G|B|S|H|O|SII|HA|OIII)$")) {
                if (result[@"filter"]) return @{@"status": @"ambiguous"};
                result[@"filter"] = label;
                toolbar = NO;
            }
            previous = label;
        }
    }
    result[@"status"] = result.count ? @"ok" : @"unavailable";
    return result;
}

static NSDictionary *readApp(BOOL request) {
    NSArray *apps = [NSRunningApplication runningApplicationsWithBundleIdentifier:@"com.ZWO.ASIAIR"];
    if (!apps.count) return @{@"status": @"closed"};
    if (apps.count != 1) return @{@"status": @"ambiguous"};
    NSDictionary *options = @{(__bridge NSString *)kAXTrustedCheckOptionPrompt: @(request)};
    if (!AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)options))
        return @{@"status": @"permission"};

    NSRunningApplication *air = apps.firstObject;
    AXUIElementRef app = AXUIElementCreateApplication(air.processIdentifier);
    AXUIElementSetMessagingTimeout(app, 0.5);
    NSArray *windows = attribute(app, @"AXWindows");
    CFRelease(app);
    if (![windows isKindOfClass:NSArray.class]) return @{@"status": @"unavailable"};
    id scene = nil;
    for (id window in windows) {
        AXUIElementRef w = (__bridge AXUIElementRef)window;
        if (![attribute(w, @"AXIdentifier") isEqual:@"SceneWindow"] &&
            ![attribute(w, @"AXTitle") isEqual:@"ASIAIR"]) continue;
        if (scene) return @{@"status": @"ambiguous"};
        scene = window;
    }
    if (!scene) return @{@"status": @"unavailable"};
    NSMutableArray *labels = [NSMutableArray array];
    int budget = 400;
    collect((__bridge AXUIElementRef)scene, labels, 0, &budget);
    return readings(labels);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        alarm(6);
        NSDictionary *result = readApp(argc == 2 && !strcmp(argv[1], "--request"));
        NSData *json = [NSJSONSerialization dataWithJSONObject:result options:0 error:nil];
        fwrite(json.bytes, 1, json.length, stdout);
        return 0;
    }
}
