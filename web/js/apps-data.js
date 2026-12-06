/* Apps: ready-made workflows for common jobs. Each is a list of steps for the Workflows page; {{name}} in a prompt is
   asked for when you run it. "from" is the index of an earlier step whose picture this step starts from. Models are
   not named here: the Workflows page picks a good one you can change. */
window.OH_APPS = [
  { id: "product-ad", category: "Marketing", name: "Product photo to short ad",
    blurb: "A clean studio shot of your product, the product in a real setting, then a short video.",
    steps: [
      { type: "image", aspect: "1:1", prompt: "Professional studio product photo of {{product}} on a seamless light background, soft shadow, sharp focus, commercial photography" },
      { type: "image", from: 0, aspect: "1:1", prompt: "The same {{product}} in a real setting: {{setting}}. Natural light, lifestyle photography, the product stays unchanged" },
      { type: "video", from: 1, aspect: "9:16", prompt: "Slow camera move around the product, soft natural light, subtle motion in the background" }] },
  { id: "social-post", category: "Marketing", name: "Square post and vertical story",
    blurb: "One idea as a square picture for the feed and a short vertical video for stories.",
    steps: [
      { type: "image", aspect: "1:1", prompt: "{{idea}}, bold composition, eye-catching, social media post" },
      { type: "video", from: 0, aspect: "9:16", prompt: "{{motion}}" }] },
  { id: "food-steam", category: "Marketing", name: "Food photo that comes alive",
    blurb: "An appetizing dish, then a video with steam, sauce or a bite.",
    steps: [
      { type: "image", aspect: "4:3", prompt: "Overhead food photograph of {{dish}}, on a rustic table, warm window light, shallow depth of field, appetizing" },
      { type: "video", from: 0, aspect: "4:3", prompt: "Steam rising from the dish, slow push-in, soft light flickering" }] },
  { id: "logo-reveal", category: "Branding", name: "Logo reveal",
    blurb: "A logo picture, then a short animated reveal.",
    steps: [
      { type: "image", aspect: "16:9", prompt: "Minimal logo mark for {{brand}}, {{style}}, centered on a clean dark background, vector style, high contrast" },
      { type: "video", from: 0, aspect: "16:9", prompt: "Logo reveal: the mark forms out of light particles, a soft glow, then settles" }] },
  { id: "album-cover", category: "Music", name: "Album cover that moves",
    blurb: "A square cover for your song, then a looping animated version.",
    steps: [
      { type: "image", aspect: "1:1", prompt: "Album cover art for a {{genre}} song called {{title}}, striking, no text" },
      { type: "video", from: 0, aspect: "1:1", prompt: "Subtle looping motion: drifting light, slow parallax, the colors breathe" }] },
  { id: "storyboard", category: "Film", name: "Three-shot storyboard",
    blurb: "A scene as an establishing shot, a medium shot and a close-up, to plan a video.",
    steps: [
      { type: "image", aspect: "16:9", prompt: "Establishing wide shot: {{scene}}, cinematic, film still" },
      { type: "image", from: 0, aspect: "16:9", prompt: "Medium shot of the same scene: {{scene}}, same place, same lighting, film still" },
      { type: "image", from: 0, aspect: "16:9", prompt: "Close-up detail from the same scene: {{scene}}, same lighting, shallow depth of field, film still" }] },
  { id: "character-sheet", category: "Film", name: "Character sheet to moving shot",
    blurb: "Design a character, show them in a new scene, then bring it to life.",
    steps: [
      { type: "image", aspect: "3:4", prompt: "Character design of {{character}}, full body, neutral pose, plain background, detailed" },
      { type: "image", from: 0, aspect: "16:9", prompt: "The same character in a new scene: {{scene}}. Keep the character's look unchanged" },
      { type: "video", from: 1, aspect: "16:9", prompt: "The character moves naturally, the camera slowly pushes in" }] },
  { id: "real-estate", category: "Property", name: "Room to walkthrough clip",
    blurb: "A well-lit interior picture, then a smooth camera move through it.",
    steps: [
      { type: "image", aspect: "16:9", prompt: "Interior photo of {{room}}, wide angle, bright natural light, real estate photography, tidy and inviting" },
      { type: "video", from: 0, aspect: "16:9", prompt: "Smooth slow camera glide forward through the room, steady, natural light" }] },
  { id: "fashion-lookbook", category: "Marketing", name: "Fashion look to runway clip",
    blurb: "A styled outfit picture, then a short walking shot.",
    steps: [
      { type: "image", aspect: "3:4", prompt: "Fashion editorial photo of a model wearing {{outfit}}, full length, studio lighting, magazine quality" },
      { type: "video", from: 0, aspect: "9:16", prompt: "The model walks toward the camera, fabric moving naturally, soft studio light" }] },
  { id: "travel-reel", category: "Travel", name: "Destination reel",
    blurb: "Three pictures of a place and a moving shot, to cut into a reel.",
    steps: [
      { type: "image", aspect: "9:16", prompt: "{{place}} at golden hour, travel photography, vivid, wide view" },
      { type: "image", aspect: "9:16", prompt: "{{place}}, a detail that locals love, travel photography, close view" },
      { type: "video", from: 0, aspect: "9:16", prompt: "Gentle drone-style move over the scene, light shifting, clouds drifting" }] }
];
