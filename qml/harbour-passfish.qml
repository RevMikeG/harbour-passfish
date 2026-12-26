import QtQuick 2.0
import Sailfish.Silica 1.0
import "pages"
ApplicationWindow {
    initialPage: Component { VaultsPage {} }
    cover: Component { CoverBackground { Label { anchors.centerIn: parent; text: "Passfish" } } }
    allowedOrientations: Orientation.Portrait
}
