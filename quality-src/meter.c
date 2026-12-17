// Single-worker adapter for Netflix libvmaf 3.0.0 integer extractors.
// A held picture always follows a retained picture, so only two luma planes
// are required. Temporal features use the reference sequence throughout.
#include <stdint.h>
#include <math.h>
#include "feature_extractor.h"
#include "feature_collector.h"
#include "libvmaf/picture.h"
#include "support.h"

extern VmafFeatureExtractor vmaf_fex_integer_adm, vmaf_fex_integer_motion, vmaf_fex_integer_vif;
static VmafFeatureExtractorContext *ctx[3];
static VmafFeatureCollector *results;
static VmafPicture frame[2];

int setup(unsigned w,unsigned h) {
    if(w<64||h<64||w>4096||h>4096||((w|h)&1)||w*h>4500000)return -1;
    VmafFeatureExtractor *extractors[]={&vmaf_fex_integer_motion,&vmaf_fex_integer_vif,&vmaf_fex_integer_adm};
    if(vmaf_feature_collector_init(&results))return -2;
    for(unsigned i=0;i<2;i++)
        if(vmaf_picture_alloc(&frame[i],VMAF_PIX_FMT_YUV400P,8,w,h))return -3;
    for(unsigned i=0;i<3;i++)
        if(vmaf_feature_extractor_context_create(&ctx[i],extractors[i],NULL))return -4;
    return frame[0].stride[0];
}
uintptr_t plane(unsigned i){return (uintptr_t)frame[i&1].data[0];}
int measure(unsigned i,int compare){
    for(unsigned f=0;f<(compare?3:1);f++)
        if(vmaf_feature_extractor_context_extract(ctx[f],&frame[i&1],NULL,&frame[(i+1)&1],NULL,i,results))return -1;
    return 0;
}
int finish(void){return vmaf_feature_extractor_context_flush(ctx[0],results);}
double read_score(unsigned i,int compare){
    double z[6],total=-rho;
    for(int j=0;j<6;j++) {
        double feature=1;
        if((compare||j==1)&&vmaf_feature_collector_get_score(results,names[j],&feature,i))return -1;
        z[j]=intercepts[j+1]+slopes[j+1]*feature;
    }
    // The 0.6.1 model uses a normalized nu-SVR, RBF kernel and score clipping.
    for(int j=0;j<sizeof(sv)/sizeof(sv[0]);j++){
        double d=0;
        for(int k=0;k<6;k++){double x=z[k]-sv[j][k+1];d+=x*x;}
        total+=sv[j][0]*exp(-gamma_rbf*d);
    }
    double raw=(total-intercepts[0])/slopes[0];
    return raw<0?0:raw>100?100:raw;
}
