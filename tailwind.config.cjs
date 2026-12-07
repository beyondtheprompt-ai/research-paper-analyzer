module.exports = {
  darkMode: ["selector", "[data-theme=\"dark\"]"],
  content: ["./templates/**/*.html", "./static/js/**/*.js"],
  theme: {extend: {
    fontFamily: {sans: ["Inter","system-ui","sans-serif"],mono: ["JetBrains Mono","monospace"]},
    colors: {brand: {50:"#EEF2FF",100:"#E0E7FF",200:"#C7D2FE",500:"#6366F1",600:"#4F46E5",700:"#4338CA",900:"#312E81"}}
  }}
};
