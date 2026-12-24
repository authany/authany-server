package service

import (
	"encoding/json"
	"testing"

	. "github.com/smartystreets/goconvey/convey"

	"github.com/authgear/authgear-server/pkg/util/clock"
)

// Authany: a project's terms and privacy pages are its own, so there is no
// default to write, and a deployment overlay could not override one written into
// the project's own translation.json. Without the two link keys the sign-up page
// shows no terms line until the project admin sets their own links.
func TestAuthanyNewProjectTranslation(t *testing.T) {
	Convey("translation.json of a new project", t, func() {
		service := AppService{
			Clock: clock.NewMockClockAt("2020-01-01T00:00:00Z"),
		}

		files, err := service.generateResources("my-app.example.com", "my-app")
		So(err, ShouldBeNil)

		var translations map[string]string
		So(json.Unmarshal(files["templates/en/translation.json"], &translations), ShouldBeNil)
		So(translations, ShouldResemble, map[string]string{
			"app.name": "my-app",
		})
	})
}
