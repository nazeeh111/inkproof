// stdin carries only base64 PNGs. One JSON object per crop follows the capability record.
#import <CoreImage/CoreImage.h>
#import <CoreML/CoreML.h>
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <Metal/Metal.h>
#import <Vision/Vision.h>

static void emit(NSDictionary *record) {
    NSData *json = [NSJSONSerialization dataWithJSONObject:record options:NSJSONWritingSortedKeys
                                                    error:NULL];
    if (!json || fwrite(json.bytes, 1, json.length, stdout) != json.length ||
        putchar('\n') == EOF || fflush(stdout) == EOF) exit(2);
}

static NSDictionary *failure(NSString *stage, NSError *error) {
    NSMutableDictionary *detail = [@{@"stage": stage} mutableCopy];
    if (error) {
        detail[@"domain"] = error.domain;
        detail[@"code"] = @(error.code);
        detail[@"message"] = error.localizedDescription;
    }
    return @{@"error": detail};
}

static NSDictionary *readCrop(NSData *png, VNRecognizeTextRequest *request, NSDictionary *options) {
    if (!png.length) return failure(@"base64", nil);
    CGImageSourceRef source = CGImageSourceCreateWithData((__bridge CFDataRef)png, NULL);
    if (!source) return failure(@"image source", nil);
    CGImageRef image = CGImageSourceCreateImageAtIndex(source, 0, NULL);
    CFRelease(source);
    if (!image) return failure(@"image decode", nil);
    VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:image
                                                                          options:options];
    CGImageRelease(image);
    if (!handler) return failure(@"image request handler", nil);
    NSError *error = nil;
    if (![handler performRequests:@[request] error:&error]) {
        return failure(@"performRequests returned false", error);
    }
    if (!request.results) return failure(@"missing results", error);
    NSMutableArray *observations = [NSMutableArray array];
    for (VNRecognizedTextObservation *result in request.results) {
        VNRecognizedText *best = [result topCandidates:1].firstObject;
        CGRect box = result.boundingBox;
        [observations addObject:@{@"text": best.string ?: @"",
                                  @"confidence": best ? @((double)best.confidence) : [NSNull null],
                                  @"rect": @[@(box.origin.x), @(box.origin.y),
                                             @(box.size.width), @(box.size.height)]}];
    }
    return @{@"observations": observations};
}

int main(void) {
    @autoreleasepool {
        VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
        request.revision = VNRecognizeTextRequestRevision3;
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.recognitionLanguages = @[@"en-US"];
        request.automaticallyDetectsLanguage = NO;
        request.usesLanguageCorrection = NO;
        request.minimumTextHeight = 0;
        NSError *error = nil;
        NSDictionary *stages = [request supportedComputeStageDevicesAndReturnError:&error];
        if (!stages.count) {
            emit(failure(@"compute stages", error));
            return 1;
        }
        for (VNComputeStage stage in stages) {
            for (id device in stages[stage]) {
                if ([device isKindOfClass:MLCPUComputeDevice.class]) {
                    [request setComputeDevice:device forComputeStage:stage];
                    break;
                }
            }
            id assigned = [request computeDeviceForComputeStage:stage];
            if (![assigned isKindOfClass:MLCPUComputeDevice.class]) {
                emit(failure([@"CPU unavailable for " stringByAppendingString:stage], nil));
                return 1;
            }
        }
        CIContext *context = [CIContext contextWithOptions:@{kCIContextUseSoftwareRenderer:@YES}];
        NSDictionary *options = context ? @{VNImageOptionCIContext: context} : @{};
        NSBundle *bundle = [NSBundle bundleForClass:VNRecognizeTextRequest.class];
        emit(@{@"revision": @(request.revision), @"cpu_stages": stages.allKeys,
               @"metal": @(MTLCreateSystemDefaultDevice() != nil),
               @"software_context": @(context != nil),
               @"framework": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"unknown",
               @"system": [NSProcessInfo processInfo].operatingSystemVersionString});
        char *line = NULL;
        size_t capacity = 0;
        ssize_t size;
        while ((size = getline(&line, &capacity, stdin)) != -1) {
            @autoreleasepool {
                @try {
                    if (size && line[size-1] == '\n') size--;
                    NSData *encoded = [NSData dataWithBytesNoCopy:line length:size freeWhenDone:NO];
                    emit(readCrop([[NSData alloc] initWithBase64EncodedData:encoded options:0],
                                  request, options));
                } @catch (NSException *exception) {
                    emit(@{@"error": @{@"stage": @"exception", @"name": exception.name,
                                       @"message": exception.reason ?: @""}});
                }
            }
        }
        free(line);
        return ferror(stdin) ? 2 : 0;
    }
}
