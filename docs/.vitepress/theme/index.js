import Theme from 'vitepress/theme-without-fonts'
import '@fontsource-variable/dm-sans/standard.css'
import '@fontsource-variable/dm-sans/standard-italic.css'
import '@fontsource-variable/jetbrains-mono'
import './style.css'
import Plate from './Plate.vue'
import Exchange from './Exchange.vue'
import Features from './Features.vue'
import Film from './Film.vue'
import Framework from './Framework.vue'
import Functions from './Functions.vue'
import Inside from './Inside.vue'
import Loop from './Loop.vue'
import Movie from './Movie.vue'
import Route from './Route.vue'
import Speed from './Speed.vue'
import Timeline from './Timeline.vue'
import Versus from './Versus.vue'

export default {
  extends: Theme,
  enhanceApp({ app }) {
    app.component('Plate', Plate)
    app.component('Exchange', Exchange)
    app.component('Features', Features)
    app.component('Film', Film)
    app.component('Framework', Framework)
    app.component('Functions', Functions)
    app.component('Inside', Inside)
    app.component('Loop', Loop)
    app.component('Movie', Movie)
    app.component('Route', Route)
    app.component('Speed', Speed)
    app.component('Timeline', Timeline)
    app.component('Versus', Versus)
  }
}
