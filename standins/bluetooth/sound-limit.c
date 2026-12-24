/* BMW's phone program doesn't choose a size for its sound buffer; the car's sound card then picks one. The pretend outputs
 * (asound.conf) have no limit, and the sound library gives up and ends the program at the first ringtone. This picks a size for
 * programs that leave it open: 0.2 s at 44.1 kHz, in four steps. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stddef.h>

typedef unsigned long Frames;
int snd_pcm_hw_params_get_period_size_max(const void *params, Frames *frames, int *direction);
int snd_pcm_hw_params_set_buffer_size_near(void *pcm, void *params, Frames *frames);
int snd_pcm_hw_params_set_period_size_near(void *pcm, void *params, Frames *frames, int *direction);

int snd_pcm_hw_params(void *pcm, void *params) {
	static int (*real)(void *, void *);
	Frames most = 0, buffer = 8820, step = 2205; int direction = 0;
	if (!real) *(void **)&real = dlsym(RTLD_NEXT, "snd_pcm_hw_params");
	if (!snd_pcm_hw_params_get_period_size_max(params, &most, &direction) && most > 1000000) {
		snd_pcm_hw_params_set_buffer_size_near(pcm, params, &buffer);
		snd_pcm_hw_params_set_period_size_near(pcm, params, &step, NULL);
	}
	return real(pcm, params);
}
