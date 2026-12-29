"""Realistic AI shots: Z-Image makes a photo, Wan 2.2 5B makes it move. Needs ComfyUI on port 8199.
   python comfy.py stills | python comfy.py clips 1 2 3"""
import json,sys,time,shutil,urllib.request as u,uuid
from pathlib import Path
B='http://127.0.0.1:8199'; SRC=Path(__file__).parent/'films/real-ai/src'
LOOK=", shot on 35mm film, natural light, shallow depth of field, documentary photograph, true skin texture, fine grain"
SHOTS={
1:("Wide view of an Indian riverside city before dawn, stone steps going down to a misty river, one lamp glowing, a lone man in a shawl untying a wooden rowing boat, deep blue light",
   "The man slowly unties the rope of the boat, mist drifts over the river, small ripples on the water, the lamp flickers, static camera"),
2:("Close portrait of an elderly Indian boatman with a white beard and a faded red scarf, sitting in his wooden boat holding an oar, river mist behind him, first orange light on his face, looking across the water",
   "The old man rows slowly, his shoulders move with the oar, he blinks and looks across the water, mist drifts behind him, gentle camera sway"),
3:("Indian flower market at sunrise, a woman in a green sari arranging heaps of orange marigold garlands, sacks of yellow flowers around her, people walking behind, warm light and dust in the air",
   "The woman lifts a marigold garland and lays it on the heap, people walk past behind her, dust floats in the sun beams, slow push in"),
4:("Inside a crowded Indian local train in the early morning, a young man in a blue shirt standing at the open door holding the handrail, wind in his hair, city blurred outside, golden light",
   "The train moves, the city rushes past outside the door, wind blows his hair and shirt, passengers sway gently, handheld camera"),
5:("A quiet empty old Indian street at sunrise, one small girl in a white and navy school uniform with two braids standing alone in the middle distance, full body, looking up at a flock of pigeons in the air between old painted buildings, long shadows, golden haze, wide shot, clear foreground",
   "Pigeons fly up between the buildings, the girl watches them, light haze drifts, very slow push in"),
}
def post(g):
    r=u.Request(B+'/prompt',json.dumps({'prompt':g}).encode(),{'Content-Type':'application/json'})
    try: i=json.load(u.urlopen(r))['prompt_id']
    except u.HTTPError as e: sys.exit(e.read().decode()[:1500])
    return i
def wait(i):
    while True:
        h=json.load(u.urlopen(B+'/history/'+i))
        if i in h:
            s=h[i]['status']
            if s['status_str']!='success': sys.exit(json.dumps(s)[-1500:])
            return h[i]['outputs']
        time.sleep(1)
def still(n,seed=11):
    return {"1":{"class_type":"UNETLoader","inputs":{"unet_name":"z_image_turbo_int8_convrot.safetensors","weight_dtype":"default"}},
     "2":{"class_type":"CLIPLoader","inputs":{"clip_name":"qwen_3_4b_fp8_mixed.safetensors","type":"lumina2"}},
     "3":{"class_type":"VAELoader","inputs":{"vae_name":"ae.safetensors"}},
     "4":{"class_type":"CLIPTextEncode","inputs":{"clip":["2",0],"text":SHOTS[n][0]+LOOK}},
     "5":{"class_type":"ConditioningZeroOut","inputs":{"conditioning":["4",0]}},
     "6":{"class_type":"ModelSamplingAuraFlow","inputs":{"model":["1",0],"shift":3.0}},
     "7":{"class_type":"EmptySD3LatentImage","inputs":{"width":1280,"height":704,"batch_size":1}},
     "8":{"class_type":"KSampler","inputs":{"model":["6",0],"positive":["4",0],"negative":["5",0],"latent_image":["7",0],"seed":seed+n,"steps":8,"cfg":1.0,"sampler_name":"res_multistep","scheduler":"simple","denoise":1.0}},
     "9":{"class_type":"VAEDecode","inputs":{"samples":["8",0],"vae":["3",0]}},
     "10":{"class_type":"SaveImage","inputs":{"images":["9",0],"filename_prefix":f"still{n}"}}}
def clip(n,img,frames=97,steps=24,seed=5):
    return {"1":{"class_type":"UnetLoaderGGUF","inputs":{"unet_name":"Wan2.2-TI2V-5B-Q4_K_M.gguf"}},
     "2":{"class_type":"CLIPLoader","inputs":{"clip_name":"umt5_xxl_fp8_e4m3fn_scaled.safetensors","type":"wan"}},
     "3":{"class_type":"VAELoader","inputs":{"vae_name":"wan2.2_vae.safetensors"}},
     "4":{"class_type":"CLIPTextEncode","inputs":{"clip":["2",0],"text":SHOTS[n][1]+". Realistic documentary footage."}},
     "5":{"class_type":"CLIPTextEncode","inputs":{"clip":["2",0],"text":"blurry, distorted face, extra fingers, deformed hands, cartoon, painting, text, watermark, oversaturated, still picture, fast motion"}},
     "6":{"class_type":"LoadImage","inputs":{"image":img}},
     "7":{"class_type":"Wan22ImageToVideoLatent","inputs":{"vae":["3",0],"width":1280,"height":704,"length":frames,"batch_size":1,"start_image":["6",0]}},
     "8":{"class_type":"ModelSamplingSD3","inputs":{"model":["1",0],"shift":8.0}},
     "9":{"class_type":"KSampler","inputs":{"model":["8",0],"positive":["4",0],"negative":["5",0],"latent_image":["7",0],"seed":seed+n,"steps":steps,"cfg":5.0,"sampler_name":"uni_pc","scheduler":"simple","denoise":1.0}},
     "10":{"class_type":"VAEDecodeTiled","inputs":{"samples":["9",0],"vae":["3",0],"tile_size":512,"overlap":64,"temporal_size":64,"temporal_overlap":8}},
     "11":{"class_type":"CreateVideo","inputs":{"images":["10",0],"fps":24.0}},
     "12":{"class_type":"SaveVideo","inputs":{"video":["11",0],"filename_prefix":f"clip{n}","format":"auto","codec":"auto"}}}
def upload(p):
    b=uuid.uuid4().hex
    d=(f'--{b}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{b}\r\nContent-Disposition: form-data; name="type"\r\n\r\ntemp\r\n'
       f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{p.name}"\r\nContent-Type: image/png\r\n\r\n').encode()+p.read_bytes()+f'\r\n--{b}--\r\n'.encode()
    u.urlopen(u.Request(B+'/upload/image',d,{'Content-Type':f'multipart/form-data; boundary={b}'})); return p.name+' [temp]'
if __name__=='__main__':
    mode,ns=sys.argv[1],[int(x) for x in sys.argv[2:]] or list(SHOTS)
    for n in ns:
        if shutil.disk_usage('C:/').free<4e9: sys.exit('stopped: under 4 GB free on C:')
        t=time.time()
        if mode=='stills': wait(post(still(n)))
        else: wait(post(clip(n,upload(sorted(SRC.glob(f'still{n}_*.png'))[-1]),121 if n in(2,5) else 97)))
        print(mode,n,round(time.time()-t),'s',flush=True)
