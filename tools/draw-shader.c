/* Build: gcc -O2 -w -o /tmp/draw-shader draw-shader.c -lEGL -lGLESv2     (as root in WSL)
   Draws a square with one pair of translated shaders, shows what the driver says, one pixel, and the speed. */
// draw-shader VERTEX FRAGMENT: draw a quad with every uniform 1 (matrices identity), print GL state and the middle pixel
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
static double now(void){struct timespec t;clock_gettime(1,&t);return t.tv_sec+t.tv_nsec/1e9;}
static char b[1<<16];
static GLuint sh(GLenum k,const char*p){FILE*f=fopen(p,"r");int n=fread(b,1,sizeof b-1,f),ok;b[n]=0;fclose(f);const char*t=b;GLuint s=glCreateShader(k);glShaderSource(s,1,&t,0);glCompileShader(s);glGetShaderiv(s,GL_COMPILE_STATUS,&ok);char l[900]="";if(!ok)glGetShaderInfoLog(s,900,0,l);printf("compile %d %s\n",ok,l);return s;}
int main(int c,char**v){(void)c;EGLDisplay d=eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA,0,0);printf("init %d\n",eglInitialize(d,0,0));eglBindAPI(EGL_OPENGL_ES_API);
EGLint ca[]={EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_NONE},n,xa[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};EGLConfig g;eglChooseConfig(d,ca,&g,1,&n);EGLContext x=eglCreateContext(d,g,0,xa);eglMakeCurrent(d,0,0,x);printf("%s | %s\n",glGetString(GL_VERSION),glGetString(GL_RENDERER));
GLuint t,fb,p=glCreateProgram();glGenTextures(1,&t);glBindTexture(GL_TEXTURE_2D,t);glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,1440,540,0,GL_RGBA,GL_UNSIGNED_BYTE,0);glGenFramebuffers(1,&fb);glBindFramebuffer(GL_FRAMEBUFFER,fb);glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,t,0);
GLuint w;static unsigned char white[16*4];memset(white,200,64);glGenTextures(1,&w);glBindTexture(GL_TEXTURE_2D,w);glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,4,4,0,GL_RGBA,GL_UNSIGNED_BYTE,white);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
glAttachShader(p,sh(GL_VERTEX_SHADER,v[1]));glAttachShader(p,sh(GL_FRAGMENT_SHADER,v[2]));glLinkProgram(p);int ok;glGetProgramiv(p,GL_LINK_STATUS,&ok);char l[900]="";glGetProgramInfoLog(p,900,0,l);printf("link %d %s\n",ok,l);if(!ok)return 1;glUseProgram(p);
int m;glGetProgramiv(p,GL_ACTIVE_UNIFORMS,&m);for(int i=0;i<m;i++){char q[80];int s;GLenum k;glGetActiveUniform(p,i,80,0,&s,&k,q);int at=glGetUniformLocation(p,q);float one[4]={1,1,1,1},id[16]={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};if(k==GL_FLOAT_MAT4)glUniformMatrix4fv(at,1,0,id);else if(k==GL_FLOAT)glUniform1f(at,1);else if(k==GL_FLOAT_VEC2)glUniform2fv(at,1,one);else if(k==GL_FLOAT_VEC3)glUniform3fv(at,1,one);else if(k==GL_FLOAT_VEC4)glUniform4fv(at,1,one);printf(" u %s\n",q);}
float quad[]={-1,-1,0,1,1,-1,0,1,-1,1,0,1,1,1,0,1};int a;glGetProgramiv(p,GL_ACTIVE_ATTRIBUTES,&a);for(int i=0;i<a;i++){char q[80];int s;GLenum k;glGetActiveAttrib(p,i,80,0,&s,&k,q);int at=glGetAttribLocation(p,q);printf(" a %s %d\n",q,at);if(at<0)continue;glVertexAttribPointer(at,k==GL_FLOAT_VEC2?2:3,GL_FLOAT,0,16,quad);glEnableVertexAttribArray(at);}
glViewport(0,0,1440,540);glDrawArrays(GL_TRIANGLE_STRIP,0,4);unsigned char px[4];printf("draw error %x\n",glGetError());glReadPixels(32,32,1,1,GL_RGBA,GL_UNSIGNED_BYTE,px);printf("pixel %d %d %d %d\n",px[0],px[1],px[2],px[3]);
static unsigned char all[1440*540*4];glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
int f=0;double t0=now();while(now()-t0<4){for(int i=0;i<40;i++)glDrawArrays(GL_TRIANGLE_STRIP,0,4);glReadPixels(0,0,1440,540,GL_RGBA,GL_UNSIGNED_BYTE,all);f++;}
printf("%.1f pictures/s (40 full-screen layers each)\n",f/(now()-t0));return 0;}
