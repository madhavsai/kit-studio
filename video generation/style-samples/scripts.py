import json
from pathlib import Path
S={}
S["vox-container"]=dict(name="Vox-style paper collage",mood="upbeat",lines=[
"This metal box changed what everything in your house costs.",
"Before 1956, ships were loaded by hand. Sack by sack, crate by crate. It could take a week.",
"Then a trucking boss named Malcolm McLean had a simple idea. Don't unload the truck. Lift the whole box.",
"In April 1956 his ship, the Ideal X, left Newark for Houston with 58 of them.",
"By one famous estimate, loading a ton by hand cost 5 dollars 86. By box? 16 cents.",
"No new engine. No new fuel. Just a box that fits everywhere."],
fx=[[.3,"stamp"],[1,"sack","land"],[1,"crate","land"],[2,"mclean","marker"],[2,"lift","whoosh.short"],[3,"ideal","whoosh.long"],[3,"58","pop"],[4,"5","stamp"],[4,"16","coin"],[5,"box","hit"]])
S["harris-route"]=dict(name="Johnny Harris-style map story",mood="focus",lines=[
"You're flying from New York to Tokyo. So why is your plane over Alaska?",
"On a flat map, the straight line crosses California and the Pacific.",
"But a flat map is a lie. It stretches everything near the poles.",
"Put the same two cities on a globe, and pull a string tight between them.",
"The string goes north. Over Canada, past Alaska, and down to Japan.",
"It looks like a detour. It is the shortest way there."],
fx=[[0,"new","tick"],[0,"tokyo","tick"],[1,"straight","marker"],[2,"lie","hit"],[3,"globe","whoosh.long"],[3,"pull","riser"],[4,"north","marker"],[5,"shortest","title"]])
S["fern-monalisa"]=dict(name="Fern-style 3D crime scene",mood="driving",volume="quiet",speed=.93,lines=[
"August 21st, 1911. The Louvre is closed for cleaning.",
"A man in a white smock walks into the Salon Carré. Nobody looks twice. He used to work here.",
"He lifts one small painting off its four hooks.",
"On a back staircase he removes the frame, and hides the panel under his smock.",
"It takes the museum more than a day to notice. For two years, the Mona Lisa sits in a trunk in his Paris apartment.",
"His name was Vincenzo Peruggia. He was caught only when he tried to sell it."],
fx=[[.2,"title"],[1,"walks","tock"],[2,"lifts","riser"],[2,"hooks","click"],[3,"removes","snap"],[4,"notice","hit"],[5,"vincenzo","drop"]])
S["lemmino-wow"]=dict(name="LEMMiNO-style dark mystery",mood="calm",speed=.92,lines=[
"On August 15th, 1977, a radio telescope in Ohio was listening to an empty patch of sky.",
"For 72 seconds, it heard something.",
"The computer printed six characters. 6, E, Q, U, J, 5.",
"Each one is a loudness. Quiet, rising, then a peak about thirty times above the noise.",
"Days later, the astronomer Jerry Ehman circled them in red, and wrote one word.",
"People have searched that patch many times since. It has never been heard again."],
fx=[[1,"heard","drop"],[2,"6","key"],[2,"e","key"],[2,"q","key"],[2,"u","key"],[2,"j","key"],[2,"5","key"],[3,"peak","riser"],[4,"circled","marker"],[5,"never","tock"]])
S["kurz-ant"]=dict(name="Kurzgesagt-style flat science",mood="warm",lines=[
"Drop an ant from an aeroplane, and it will probably just walk away.",
"Every falling thing is pulled down by its weight, and pushed back by the air.",
"Make an animal ten times longer, and its skin grows a hundred times. But its weight grows a thousand times.",
"So big animals have too much weight, and not enough skin to catch the air.",
"A mouse gets a bump. A human breaks. A horse, sadly, splashes.",
"And the ant? It drifts down like a tiny parachute, and gets on with its day."],
fx=[[0,"drop","whoosh.long"],[1,"weight","pop"],[1,"air","pop"],[2,"ten","pop"],[2,"hundred","pop"],[2,"thousand","land"],[4,"bump","land.light"],[4,"breaks","land"],[4,"splashes","hit"],[5,"parachute","swell"]])
S["math-odd"]=dict(name="3Blue1Brown-style maths",mood="calm",speed=.94,lines=[
"Add up odd numbers, starting from one, and something strange happens.",
"One. One plus three is four. Plus five is nine. Plus seven is sixteen.",
"Every answer is a perfect square. Why?",
"Don't calculate. Look. One is a single dot. Three more wrap around its corner.",
"Five wrap around that. Then seven. Then nine. Each odd number is an L that grows the square by one.",
"So the first n odd numbers must add up to n squared. No algebra needed."],
fx=[[1,"three","tick"],[1,"five","tick"],[1,"seven","tick"],[3,"single","pop"],[3,"wrap","pop"],[4,"five","pop"],[4,"seven","pop"],[4,"nine","pop"],[5,"n","title"]])
S["cutaway-lock"]=dict(name="Jared Owen-style 3D cutaway",mood="focus",lines=[
"This is the lock on your front door. Let's open it up and see how it works.",
"Inside is a cylinder that wants to turn. Five pairs of pins stop it.",
"Each pair is cut at a different height, and a spring pushes it down.",
"With no key, the blue pins cross the gap, and the cylinder is stuck.",
"Slide in the right key, and every ridge lifts its pin by exactly the right amount.",
"Now all the gaps line up. The cylinder turns, and the door opens."],
fx=[[0,"open","whoosh.short"],[1,"pins","tick"],[2,"spring","click"],[3,"stuck","land"],[4,"slide","riser"],[5,"line","snap"],[5,"turns","click.confirm"]])
S["over-emu"]=dict(name="OverSimplified-style comedy history",mood="upbeat",speed=1.02,lines=[
"In 1932, Australia declared war. On birds.",
"Around twenty thousand emus had marched into the wheat farms, and they were hungry.",
"So the army sent Major Meredith, two machine guns, and ten thousand rounds.",
"The emus did not line up. They split into small groups, and ran.",
"One gun was mounted on a truck. The truck could not keep up.",
"After about a month, the army went home. Final score. Emus, one. Army, zero."],
fx=[[0,"birds","hit"],[1,"marched","tick"],[2,"meredith","pop"],[2,"two","pop"],[2,"ten","pop"],[3,"ran","whoosh.short"],[4,"truck","land"],[5,"final","riser"],[5,"one","bell"],[5,"zero","drop"]])
S["board-eiffel"]=dict(name="MagnatesMedia-style evidence board",mood="driving",volume="quiet",lines=[
"In 1925, one man sold the Eiffel Tower. He did not own it.",
"Victor Lustig read in a newspaper that the tower was costing Paris a fortune to repair.",
"So he printed fake government letters, and invited scrap metal dealers to a luxury hotel.",
"The tower will be sold for scrap, he said. Keep it secret.",
"One dealer, André Poisson, paid. Lustig took the cash, and ran to Austria.",
"Poisson was too embarrassed to call the police. So Lustig came back, and tried to sell it again."],
fx=[[0,"sold","stamp"],[1,"newspaper","snap"],[2,"letters","land"],[2,"dealers","snap"],[3,"secret","stamp"],[4,"paid","coin"],[4,"ran","whoosh.short"],[5,"again","hit"]])
S["bbg-upi"]=dict(name="ByteByteGo-style system diagram",mood="focus",lines=[
"You scan a QR code, and pay. What happens in the next few seconds?",
"Your app sends the payment request to its partner bank, which passes it to NPCI, the switch in the middle.",
"NPCI asks your bank to take the money out. Your PIN is checked here, not in the app.",
"Your bank says done. Only then does NPCI ask the shop's bank to add the money.",
"Both answers go back through the switch, and two phones say, paid.",
"One rule keeps it safe. If the second step fails, the first one is reversed."],
fx=[[0,"scan","click"],[1,"partner","pop"],[1,"npci","pop"],[2,"bank","pop"],[2,"pin","click.confirm"],[3,"add","coin"],[4,"paid","bell"],[5,"reversed","whoosh.short"]])
S["ps1-auto"]=dict(name="PS1 low-poly game",mood="driving",tall=True,speed=1.03,lines=[
"New mission. Reach the exam hall. Three minutes.",
"Your auto has one speed. Your mother has already called twice.",
"Cow on the road. Do not honk. She has right of way.",
"One minute left. Take the shortcut.",
"You made it. The exam is tomorrow."],
fx=[[0,"new","riser"],[0,"three","tick"],[1,"called","bell"],[2,"cow","hit"],[3,"one","tick"],[3,"shortcut","whoosh.long"],[4,"made","coin"],[4,"tomorrow","drop"]])
S["real-footage"]=dict(name="Real-footage documentary",mood="calm",speed=.92,volume="normal",lines=[
"This is not a film set. These are real people, in San Francisco, in April 1906.",
"The Miles brothers fixed a camera to the front of a cable car, and let it roll down Market Street.",
"Nobody has right of way. Boys run in front of the camera, just to be seen.",
"The negative was sent to New York by train.",
"Days later, at 5:12 in the morning, the earthquake came.",
"Then the fire. Most of the street you just saw was gone."],
fx=[[4,"earthquake","drop"]])
S["real-ai"]=dict(name="Realistic AI film",mood="calm",speed=.9,lines=[
"Before the city wakes up, someone is already working.",
"He has rowed this water for forty years. He knows it by its sound.",
"By six, the flowers have reached the market.",
"By seven, the first train is full.",
"Every morning looks ordinary. Until you stop, and watch."],
fx=[])
if __name__=="__main__":
  for k,s in S.items():
    p=Path(__file__).parent/"films"/k; p.mkdir(parents=True,exist_ok=True); (p/"script.json").write_text(json.dumps(s,indent=1,ensure_ascii=False),encoding="utf-8")
