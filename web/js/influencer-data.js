/* The character builder's choices: one row per group, each option is [label, words for the prompt]. */
window.OH_INFLUENCER = {
  tabs: [
    { id: "face", label: "Face", groups: [
      { id: "gender", label: "Gender", options: [["Woman", "woman"], ["Man", "man"], ["Non-binary", "non-binary person"]] },
      { id: "age", label: "Age", options: [["Early 20s", "in their early twenties"], ["Late 20s", "in their late twenties"], ["30s", "in their thirties"], ["40s", "in their forties"], ["50s and up", "in their fifties"]] },
      { id: "origin", label: "Look / origin", options: [["East Asian", "East Asian"], ["South Asian", "South Asian"], ["Southeast Asian", "Southeast Asian"], ["Black", "Black, of African descent"], ["Latina / Latino", "Latin American"], ["Middle Eastern", "Middle Eastern"], ["White", "white European"], ["Mixed heritage", "mixed heritage"]] },
      { id: "face", label: "Face shape", options: [["Oval", "oval face"], ["Round", "round face"], ["Square jaw", "strong square jaw"], ["Heart", "heart-shaped face"], ["Long", "long narrow face"]] },
      { id: "eyes", label: "Eyes", options: [["Dark brown", "dark brown eyes"], ["Almond", "almond-shaped eyes"], ["Green", "green eyes"], ["Blue", "blue eyes"], ["Hazel", "hazel eyes"], ["Gray", "gray eyes"]] },
      { id: "skin", label: "Skin", options: [["Fair", "fair skin"], ["Light", "light skin"], ["Olive", "olive skin"], ["Tan", "tan skin"], ["Brown", "brown skin"], ["Deep brown", "deep brown skin"], ["Freckles", "freckled skin"]] },
      { id: "hair", label: "Hair", options: [["Long straight black", "long straight black hair"], ["Long wavy brown", "long wavy brown hair"], ["Short bob", "a sleek short bob"], ["Curly", "voluminous natural curls"], ["Buzz cut", "a buzz cut"], ["Blonde waves", "blonde beach waves"], ["Red ponytail", "red hair in a high ponytail"], ["Braids", "long box braids"], ["Silver pixie", "a silver pixie cut"], ["Slicked back", "slicked-back dark hair"]] },
      { id: "expression", label: "Expression", options: [["Soft smile", "a soft natural smile"], ["Confident smirk", "a confident smirk"], ["Serious", "a calm serious look"], ["Laughing", "laughing"], ["Mysterious", "a mysterious gaze"]] }
    ] },
    { id: "body", label: "Body", groups: [
      { id: "build", label: "Build", options: [["Slim", "slim build"], ["Athletic", "athletic build"], ["Curvy", "curvy build"], ["Muscular", "muscular build"], ["Petite", "petite frame"], ["Tall and lean", "tall and lean"], ["Plus-size", "plus-size body"]] },
      { id: "marks", label: "Details", options: [["None", ""], ["Tattoos", "visible tattoos"], ["Freckles and moles", "beauty marks"], ["Piercings", "ear and nose piercings"], ["Scar", "a small scar on the cheek"]] }
    ] },
    { id: "style", label: "Style", groups: [
      { id: "outfit", label: "Outfit", options: [["Streetwear", "wearing trendy streetwear"], ["Business casual", "wearing a tailored business-casual outfit"], ["Athleisure", "wearing athleisure"], ["Evening", "wearing an elegant evening outfit"], ["Y2K", "wearing a Y2K outfit"], ["Vintage 70s", "wearing a vintage 1970s outfit"], ["Cozy knit", "wearing a cozy knit sweater"], ["Techwear", "wearing black techwear"], ["Boho", "wearing a bohemian outfit"], ["All black", "wearing a minimalist all-black outfit"]] },
      { id: "extras", label: "Accessories", options: [["None", ""], ["Glasses", "wearing glasses"], ["Sunglasses", "wearing sunglasses"], ["Gold jewelry", "wearing gold jewelry"], ["Headphones", "wearing headphones"], ["Cap", "wearing a baseball cap"]] },
      { id: "place", label: "Setting", options: [["City, golden hour", "on a city street at golden hour"], ["Cafe window", "by a cafe window"], ["White studio", "against a clean white studio backdrop"], ["Beach sunset", "on a beach at sunset"], ["Neon night", "in a neon-lit city at night"], ["Hotel lobby", "in a luxury hotel lobby"], ["Park", "in a green park"], ["Gym", "in a modern gym"], ["Rooftop", "on a rooftop terrace"]] },
      { id: "shot", label: "Shot", options: [["Close-up portrait", "close-up portrait"], ["Waist up", "waist-up shot"], ["Full body", "full-body shot"]] },
      { id: "look", label: "Photo look", options: [["Editorial", "clean editorial photography"], ["35mm film", "35mm film look with fine grain"], ["Selfie", "casual smartphone selfie"], ["Cinematic", "cinematic lighting"], ["Magazine cover", "glossy magazine cover"]] }
    ] }
  ]
};
