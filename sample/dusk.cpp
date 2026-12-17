// Procedural test movie. Spherical planet and shadowed ring plane in a star field,
// receding mountain silhouettes, specular water and a drifting foreground.
#include <cmath>
#include <cstdint>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
using namespace std;
struct C {float r,g,b;
C operator+(C a)const{return {r+a.r,g+a.g,b+a.b};}
C operator*(float s)const{return {r*s,g*s,b*s};}};
float sat(float x){return max(0.f,min(x,1.f));}
C mix(C a,C b,float t){return a*(1-sat(t))+b*sat(t);}
float sq(float v){return v*v;}
float hash(int x,int y){uint32_t k=(uint32_t)x*0x9e3779b9u+(uint32_t)y*0x79b98763u;k=(k^(k>>16))*0x7feb352du;k=(k^(k>>15))*0x846ca68bu;return (k^(k>>16))/4294967296.f;}
float noise(float x,float y){int i=floorf(x),j=floorf(y);x-=i;y-=j;x=x*x*(3-2*x);y=y*y*(3-2*y);return ((1-x)*hash(i,j)+x*hash(i+1,j))*(1-y)+((1-x)*hash(i,j+1)+x*hash(i+1,j+1))*y;}
float fb(float x,float y,int levels=6){float z=0,a=.54;for (int i=0;i<levels;i++){z+=a*(noise(x,y)-.5);a*=.52;x=x*2.06+32.02;y=y*2.02+7.41;}return z;}
constexpr int W=1280,H=720;
constexpr float L=W/(float)H, sea=.793;
const C gold={255,179,96}, rose={228,89,59}, blue={26,53,81},violet={37,31,63},slate={9,21,39},sun={255,234,162};
C sky(float x,float y,float t) {
 float X=x+.052f*t, Y=y-.013f*t;
 float dx=X-.946,dy=Y-.357,r=sqrtf(dx*dx+dy*dy);
 C c=mix({6,18,42},blue,Y*2.35);
 c=mix(c,{156,85,106},(Y-.16)*3.25);
 c=mix(c,{245,122,70},(Y-.39)*4.9);
 c=mix(c,{255,205,134},(Y-.55)*7.5);
 c=c+gold*(.13f*expf(-4*r));
 float skyfog=fb(X*2+fb(X*3,Y*4),Y*4,5);
 c=c+C{97,119,164}*(skyfog*.76f);
 // Star field, glimmer and two thin shooting trails
 for(int k=0;k<2;k++) {
  float size=k?25:62,u=X*size+9*k,v=Y*size;
  int i=floorf(u),j=floorf(v); float h=hash(i+8,j+13);
  if(h>.72){
   float q=sq(u-i-hash(i+8,j))+sq(v-j-hash(i,j+40));
   c=c+C{180,204,229}*(expf(-q*(k?2050:520))*sat(1.3f-Y*2.6f)*(.54f+.4f*sinf(312*h+t*14)));
   if(h>.95)c=c+C{40,62,86}*expf(-q*40);
  }
 }
 float streak=X-fmodf(t*2.f+.36f,2.4f);
 if(streak>0)c=c+sun*(expf(-streak*16-abs(Y-.093f+streak*.31f)*800)*.9f);
 // Large gas giant and rings in tilted coordinates
 float u=dx*.956-dy*.293,v=dx*.293+dy*.956;
 float rad=.255f, z=sqrtf(max(0.f,rad*rad-r*r));
 float limb=sat((rad-r)*1000+.5);
 float rr=sqrtf(u*u+v*v*25);
 float light=sat((.46f*u+.68f*v+.37f*z)/rad);
 c=c+gold*(.42f*expf(-fabsf(r-rad)*28.f)*sat(1+dy*3));
 if(limb>0){
  float s=v*16+.38*z+fb(u*6+t*.4,v*12,4)*.83;
  float belts=fb(u*1.9+t*.45,s*2,5);
  C ball=mix({127,56,70},{255,191,122},.49+1.61*belts);
  ball=mix({15,25,55},ball,.12+light*.92);
  ball=ball+gold*(powf(r/rad,17)*(.23+light*.82));
  if(v>0 && v<.042f && u>0)ball=ball*(.73+.25f*sat(v/.04f));
  c=mix(c,ball,limb);
 }
 if(rr>.328f && rr<.588f && (v>0 || r>rad)){
  float w=(rr-.328f)/.26f;
  float a=(.45+noise(rr*551,2)*.4+.23f*sinf(rr*157))*
      sat(w*9)*sat((1-w)*6)*(1-.92f*expf(-sq((w-.642f)*65)))*(1-.75f*expf(-sq((w-.2f)*47)));
  C ring=mix({84,64,99},{255,201,147},.28+noise(rr*259,5)*.6f+.4f*u);
  if(u<-.1 && v<0)ring=ring*.63f;
  c=mix(c,ring,a);
 }
 // distant moon
 float mr=sqrtf(sq(X-.322f)+sq(Y-.273f));
 c=c+gold*(expf(-mr*20)*.41f);
 if(mr<.04f)c=mix(c,{255,208,141},sat((X-.32f)*14+(Y-.27f)*15+mr*6+.36));
 // wind-blown, translucent clouds
 if(y>.31f){
  float q=fb((x+.046f*t)*4,y*24,5)+.25f*fb(x*3,y*55);
  c=mix(c,{105,55,81},sat((q-.018f)*2.25f)*sat((y-.32f)*3));
  c=c+gold*(expf(-sq((q-.055f)*22))*.21f*sat((y-.36f)*5));
 }
 return c;
}
float ridge(float x,int k){
 float h=fb(x*3.5,2.7f+k*11.4f,8);
 float valley=fabsf(x-.95f);
 return .629f+.045f*k+.24*h-.185f*valley*valley-.06f*abs(h);
}
uint8_t frame[H][W][3];
void paint(int i,int j,C c){float dith=(hash(i,j)-.5f)*2;
 frame[j][i][0]=sat((c.r+dith)/255)*255;frame[j][i][1]=sat((c.g+dith)/255)*255;frame[j][i][2]=sat((c.b+dith)/255)*255;}
int main(int argc,char**argv){
 int count=argc>1?atoi(argv[1]):192;
 for(int f=0;f<count;f++){
 float t=f/192.f;
 #pragma omp parallel for
 for(int i=0;i<W;i++){
 float x=i/(float)H;
 float m[4];
 for(int k=0;k<4;k++)m[k]=min(.792f,ridge(x+(.068f+.026f*k)*t,k));
 for(int j=0;j<H;j++){
 float y=j/(float)H;
 C c;
 if(y<sea){
  c=sky(x,y,t);
  for(int k=0;k<4;k++)if(y>m[k]){
    C base=mix({159,69,84},{11,26,46},k*.34f);
    float a=sat((y-m[k])*5);
    float texture=fb((x+(.068f+.026f*k)*t)*45+y*29,9*k+y*16);
    c=mix(base,gold,.06f+texture*.47f*(1-a)+a*.16f);
    if(y-m[k]<.002 && k<2)c=c+gold*.28f;
    c=c+gold*(.21f*expf(-abs(y-.778f)*26)*sat(1.55f-k*.47f));
  }
 }else{
  float d=(y-sea)/.207f;
  float waves=fb(x*17+t*2,32/(.6+d)+t*3,5)+.25f*fb(x*72,470*y+t,4);
  float path=expf(-sq((x-.945f+.03f*t+waves*.32f)/(.21f+d*.14f)));
  c=mix({146,78,100},slate,d*.85f+waves*.8f);
  c=mix(c,gold,path*sat(.81f-d*.53f+waves*1.4f));
  c=c+sun*sat((waves-.115f)*8)*path*(.92f-.25f*d);
  float shore=fb(x*4+t*1.4f,33,6)+.27f*fb(x*45+t*15,34);
  if(d>1.32f-.88f*abs(x-.9f)+shore*.54f)c=slate*.59f;
 }
 c=c*(1.f-.16f*(sq(x-.88f)+sq(y-.5f)));
 paint(i,j,c);
 }
 }
 fwrite(frame,1,sizeof(frame),stdout);
 }
}
