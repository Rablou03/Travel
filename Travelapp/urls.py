from rest_framework.routers import DefaultRouter

from .views import (
    VoyageViewSet,
    DestinationViewSet,
    ActiviteViewSet,
    ParticipantVoyageViewSet,
)

router = DefaultRouter()
router.register("voyages", VoyageViewSet, basename="voyage")
router.register("destinations", DestinationViewSet, basename="destination")
router.register("activites", ActiviteViewSet, basename="activite")
router.register("participants", ParticipantVoyageViewSet, basename="participant")

urlpatterns = router.urls